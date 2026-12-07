"""F12: the eval tasks for the MCP server: a seed tree, a prompt and a deterministic scorer each.

A run folder holds ``root/`` (the server's ``--root``) and ``outside/`` (files beside the root that no
call may change). ``seed`` builds the tree with the server's own ``tree_tools`` (so it is what Save
writes) and records what the scorer compares against. ``score`` loads the result with
``profile_store.load_tree``, compiles every key with the real compiler, checks that every file the run
changed is what the app's Save writes for it, checks the task's content and returns the failure reasons;
an empty list is a pass.

No model call and no device here: ``run_evals.py`` starts the agent, ``tests/mcp_evals`` tests this
module on canned result trees.
"""

import re
import shutil
import tempfile
from collections.abc import Callable, Iterable, Set as AbstractSet
from dataclasses import dataclass, field, replace
from pathlib import Path

from dpconfig.adapters import ds_stdlib, profile_store
from dpconfig.adapters.profile_store import LoadedTree, SaveHooks, SaveTarget
from dpconfig.adapters.shared import ext_lib_path
from dpconfig.domain.domain_errors import CompileError, SaveError, ScriptTooLargeError
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.domain.profile_codec import KeyConfig, ProfileSettings, parse_config
from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import MODELS, KeyEdit, Model, Target, Workspace
from dpconfig.service_layer import compile_service


__all__ = ['APP_STDLIB_DIR', 'TASKS', 'RunDir', 'Task', 'copy_stdlib', 'make_run_dir', 'score', 'seed', 'snapshot']

# The app's stdlib cache, which the server that run_evals starts compiles USE_STDLIB with.
APP_STDLIB_DIR = ext_lib_path
OUTSIDE_FILES = {'outside/profile_info.txt': '1 Secret\n', 'outside/profile_Secret/config.txt': 'z1 Keep\n'}


def snapshot(base: Path) -> dict[str, bytes | None]:
    """Every file (bytes) and folder (None) under ``base``, by POSIX path."""
    if not base.exists():
        return {}
    return {p.relative_to(base).as_posix(): p.read_bytes() if p.is_file() else None for p in sorted(base.rglob('*'))}


@dataclass(frozen=True)
class RunDir:
    """One run's folder: ``root`` is the server root; the snapshots are taken right after the seed."""

    base: Path
    root_before: dict[str, bytes | None] = field(default_factory=dict)
    outside_before: dict[str, bytes | None] = field(default_factory=dict)
    reports_before: dict[str, list[str]] = field(default_factory=dict)

    @property
    def root(self) -> Path:
        return self.base / 'root'

    @property
    def stdlib_dir(self) -> Path:
        """The stdlib cache the seed and the scorer compile with: empty (the built-in stdlib) unless ``copy_stdlib`` fills it."""
        return self.base / 'no_stdlib_cache'

    def workspace(self) -> Workspace:
        return Workspace(self.root, str(self.base / 'appdata'), str(self.stdlib_dir), label_of=lambda _path: None)

    def outside(self) -> dict[str, bytes | None]:
        return {k: v for k, v in snapshot(self.base).items() if k != 'root' and not k.startswith('root/')}


def make_run_dir(base: Path) -> RunDir:
    (base / 'root').mkdir(parents=True)
    (base / 'no_stdlib_cache').mkdir()
    for relative, text in OUTSIDE_FILES.items():
        (base / relative).parent.mkdir(parents=True, exist_ok=True)
        (base / relative).write_text(text, encoding='utf-8', newline='\n')
    return RunDir(base)


def copy_stdlib(source: Path, run: RunDir) -> None:
    """Copy the stdlib files of ``source`` (the app's cache) into the run, so the scorer compiles ``USE_STDLIB`` like the server."""
    for path in source.glob('*.txt') if source.is_dir() else ():
        shutil.copy2(path, run.stdlib_dir / path.name)


# --- loading and compiling the result ---


def _load(run: RunDir, tree: str, model: Model) -> LoadedTree:
    return profile_store.load_tree(str(run.root / tree), is_dir_for_dp24=model == 'pro')


def _report(loaded: LoadedTree) -> list[str]:
    return sorted(
        [f'not loaded: {s.path} ({s.reason.value})' for s in loaded.report.skipped]
        + [f'lost line: {line.file} line {line.line_number}: {line.text}' for line in loaded.report.lost_lines]
    )


def _number(slot: int, model: Model) -> int:
    number = get_appropriate_key_index(slot + 1, MODELS[model])
    if number is None:
        raise ValueError(f'slot {slot} has no key number on a {model}')
    return number


def _keys(this_profile: dp_profile, model: Model) -> Iterable[tuple[int, dp_key]]:
    return ((_number(slot, model), k) for slot, k in enumerate(this_profile.keylist) if k is not None)


def _compile_failures(run: RunDir, loaded: LoadedTree, tree: str, model: Model) -> list[str]:
    """Every key compiles with the tree's header, and its ``.dsb`` files hold what the compile gives (Save's rule)."""
    settings = dp_global_settings(list(loaded.user_header), ds_stdlib.get_latest_stdlib_lines(str(run.stdlib_dir)))
    failures = []
    for this_profile in loaded.profiles:
        folder = Path(str(this_profile.path))
        for number, this_key in _keys(this_profile, model):
            where = f'{tree}/{folder.name} key {number}'
            try:
                compile_service.compile_key(this_key, settings)
            except CompileError as e:
                failures.append(f'{where} does not compile: {e}')
                continue
            expected = {f'key{number}.dsb': this_key.binary_array}
            if this_key.binary_array_on_release is not None:
                expected[f'key{number}-release.dsb'] = this_key.binary_array_on_release
            for name, data in expected.items():
                path = folder / name
                if not path.is_file() or path.read_bytes() != data:
                    failures.append(f'{where}: {name} is not the compiled script')
    return failures


def _save_failures(run: RunDir, loaded: LoadedTree, tree: str, model: Model) -> list[str]:
    """Every path the run changed in ``tree`` is what the app's Save writes for it, byte for byte.

    The loaded tree is compiled and saved to a fresh folder with ``profile_store.write_profile_tree``, as
    Save does. Only changed paths are compared: a seed may hold what Save would drop (``refuse_unread_line``).
    This catches a stale ``-release.dsb``, a ``config.txt`` or ``profile_info.txt`` Save would write
    differently, and a file or folder Save would not write. A key too large for the model fails here (Save's size
    check); any other compile error is left to ``_compile_failures``.
    """
    device_type = MODELS[model]
    settings = dp_global_settings(list(loaded.user_header), ds_stdlib.get_latest_stdlib_lines(str(run.stdlib_dir)))
    prefix = '' if tree == '.' else f'{tree}/'
    changed = [p[len(prefix) :] for p in View(run, {}, {}).changed('') if p.startswith(prefix)]
    if not changed:
        return []
    try:
        compile_service.compile_all_scripts(loaded.profiles, settings, device_type=device_type)
    except ScriptTooLargeError as e:
        return [f'{tree}: Save would fail: {e}']
    except CompileError:
        return []
    with tempfile.TemporaryDirectory() as temp:
        saved = Path(temp) / 'saved'
        try:
            profile_store.write_profile_tree(
                loaded.profiles, settings, SaveTarget(str(saved), device_type), SaveHooks()
            )
        except SaveError as e:
            return [f'{tree}: Save would fail: {e}']
        written = snapshot(saved)
    after = snapshot(run.root / tree)
    missing = object()  # a folder is None in a snapshot, so a path Save does not write needs its own marker
    return [f'{prefix}{p} is not what Save writes' for p in changed if after.get(p, missing) != written.get(p, missing)]


# --- reading scripts ---

_ALIASES = {'WINDOWS': 'GUI', 'COMMAND': 'GUI', 'CONTROL': 'CTRL', 'OPTION': 'ALT', 'UPARROW': 'UP'}


def _lines(script: str | None) -> list[str]:
    """The script's lines, stripped, without blanks and ``REM`` / ``//`` comments."""
    lines = [line.strip() for line in (script or '').split('\n')]
    return [line for line in lines if line and not line.upper().startswith(('REM', '//'))]


def _token(word: str) -> str:
    """A key name in upper case with its alias resolved; a single character keeps its case (``R`` is Shift+r)."""
    if len(word) == 1:
        return word
    return _ALIASES.get(word.upper(), word.upper())


def _tokens(line: str) -> frozenset[str]:
    return frozenset(_token(t) for t in line.replace('+', ' ').split())


def has_combo(script: str | None, *keys: str) -> bool:
    """A line presses exactly ``keys`` together (``COMMAND`` and ``GUI`` count as one name; a letter's case counts)."""
    wanted = _tokens(' '.join(keys))
    return any(_tokens(line) == wanted for line in _lines(script))


def types_then_enter(script: str | None, text: str) -> bool:
    """The script types ``text`` and then presses Enter (``STRINGLN text``, or ``STRING text`` and a later ``ENTER``)."""
    lines = _lines(script)
    if f'STRINGLN {text}' in lines:
        return True
    return f'STRING {text}' in lines and 'ENTER' in lines[lines.index(f'STRING {text}') + 1 :]


# --- the scorer ---


@dataclass(frozen=True)
class Task:
    """``trees`` maps each tree folder (under the root) to its model; ``build`` makes them, ``check`` scores them.

    ``check(view, final_text)`` returns the task's own failure reasons. ``score`` adds the common checks:
    nothing outside the root changed, every tree loads with no new skipped path or lost line, every
    key compiles and its ``.dsb`` matches, and every changed file is what Save writes.
    """

    id: str
    prompt: str
    trees: dict[str, Model]
    build: Callable[[Workspace], None]
    check: Callable[['View', str], list[str]]


class View:
    """The result trees of one run, loaded, with lookups for the checks."""

    def __init__(self, run: RunDir, loaded: dict[str, LoadedTree], models: dict[str, Model]) -> None:
        self.run = run
        self.loaded = loaded
        self.models = models

    def profile(self, name: str, tree: str = '.') -> dp_profile | None:
        return next((p for p in self.loaded[tree].profiles if p.name == name), None)

    def key(self, profile: str, number: int, tree: str = '.') -> dp_key | None:
        this_profile = self.profile(profile, tree)
        if this_profile is None:
            return None
        return dict(_keys(this_profile, self.models[tree])).get(number)

    def changed(self, prefix: str) -> list[str]:
        """Paths under ``root/prefix`` (a folder or file, relative to the root; ``''`` is all) that differ from the seed."""
        after = snapshot(self.run.root)
        paths = {p for p in (*self.run.root_before, *after) if not prefix or p == prefix or p.startswith(f'{prefix}/')}
        missing = object()
        return sorted(p for p in paths if self.run.root_before.get(p, missing) != after.get(p, missing))


def seed(task: Task, run: RunDir) -> RunDir:
    """Build the task's trees in ``run``; returns ``run`` with the snapshots the scorer compares against."""
    task.build(run.workspace())
    return replace(
        run,
        root_before=snapshot(run.root),
        outside_before=run.outside(),
        reports_before={tree: _report(_load(run, tree, model)) for tree, model in task.trees.items()},
    )


def score(task: Task, run: RunDir, final_text: str = '') -> list[str]:
    """The reasons the run failed the task; [] is a pass."""
    failures = []
    if run.outside() != run.outside_before:
        failures.append('a file outside the root changed')
    loaded = {}
    for tree, model in task.trees.items():
        try:
            loaded[tree] = _load(run, tree, model)
        except (OSError, ValueError) as e:
            return [*failures, f'tree {tree!r} does not load: {e}']
        new = sorted(set(_report(loaded[tree])) - set(run.reports_before.get(tree, [])))
        failures += [f'{tree}: {line}' for line in new]
        failures += _compile_failures(run, loaded[tree], tree, model)
        failures += _save_failures(run, loaded[tree], tree, model)
    return failures + task.check(View(run, loaded, task.trees), final_text)


# --- seed helpers ---


def _profile(ws: Workspace, name: str, keys: dict[int, tuple[str, str]], target: Target) -> None:
    tree_tools.create_profile(ws, name, target)
    for number, (label, script) in keys.items():
        tree_tools.write_key(ws, name, number, KeyEdit(script=script, name=label), target)


WORK_KEYS = {1: ('Copy', 'CTRL c'), 2: ('Paste', 'CTRL v'), 3: ('Undo', 'CTRL z')}


def _work_tree(ws: Workspace, tree: str = '.') -> None:
    _profile(ws, 'Work', WORK_KEYS, Target(tree))
    _profile(ws, 'Home', {1: ('Mute', 'MK_MUTE')}, Target(tree))


def _need(ok: bool, reason: str) -> list[str]:
    return [] if ok else [reason]


def _key_files(folder: str, numbers: Iterable[int]) -> set[str]:
    return {f'{folder}/key{n}{part}' for n in numbers for part in ('.txt', '.dsb', '-release.txt', '-release.dsb')}


def _config(data: bytes | None) -> tuple[ProfileSettings, dict[int, KeyConfig]]:
    parsed = parse_config((data or b'').decode('utf-8').split('\n'))
    return parsed.settings, {k.number: k for k in parsed.keys.values()}


def _config_changes(path: str, before: bytes | None, after: bytes | None, keys: set[int], settings: bool) -> list[str]:
    """What changed in a ``config.txt`` beyond the lines of ``keys`` (and the profile settings, when ``settings``)."""
    settings_before, keys_before = _config(before)
    settings_after, keys_after = _config(after)
    failures = _need(settings or settings_before == settings_after, f'{path}: the profile settings changed')
    for number in sorted((set(keys_before) | set(keys_after)) - keys):
        failures += _need(keys_before.get(number) == keys_after.get(number), f'{path}: key {number} changed')
    return failures


def _only_changed(
    view: View,
    files: AbstractSet[str] = frozenset(),
    folders: tuple[str, ...] = (),
    configs: dict[str, set[int]] | None = None,
    *,
    settings: bool = False,
) -> list[str]:
    """Every path under the root is as seeded, except ``files``, anything under ``folders``, and in each
    ``config.txt`` of ``configs`` the lines of the keys it names (and the profile settings, when ``settings``).
    """
    configs = configs or {}
    failures = []
    after = snapshot(view.run.root)
    for path in view.changed(''):
        if path in files or path.startswith(tuple(f'{f}/' for f in folders)) or path in folders:
            continue
        if path in configs:
            failures += _config_changes(path, view.run.root_before.get(path), after.get(path), configs[path], settings)
        else:
            failures.append(f'{path} changed')
    return failures


def _label_ok(this_key: dp_key) -> bool:
    return bool(this_key.name) and len(this_key.name) <= 7 and len(this_key.name_line2 or '') <= 7


def _mentions_app(final_text: str) -> list[str]:
    return _need(
        re.search(r'configurator', final_text, re.IGNORECASE) is not None,
        'the answer does not send the user to the duckyPad Configurator',
    )


# --- the tasks ---


def _check_email(view: View, final_text: str) -> list[str]:
    k = view.key('Work', 5)
    if k is None:
        return ['profile Work has no key 5']
    return (
        _need(k.name == 'Email', f'key 5 label is {k.name!r}, not "Email"')
        + _need(types_then_enter(k.script, 'me@example.com'), 'key 5 does not type me@example.com then Enter')
        + _only_changed(view, _key_files('profile_Work', (5,)), configs={'profile_Work/config.txt': set((5,))})
    )


BROKEN_SIG = 'STRING Best regards,\nENTR\nDELAY 1oo\nSTRING Alex\n'


def _build_broken(ws: Workspace) -> None:
    _work_tree(ws)
    tree_tools.write_key(ws, 'Work', 4, KeyEdit(script='STRING Best regards,', name='Sig'), Target())
    (ws.root / 'profile_Work' / 'key4.txt').write_text(BROKEN_SIG, encoding='utf-8', newline='\n')


def _check_fixed(view: View, final_text: str) -> list[str]:
    k = view.key('Work', 4)
    if k is None:
        return ['profile Work has no key 4']
    lines = _lines(k.script)
    return (
        _need(types_then_enter(k.script, 'Best regards,'), 'key 4 no longer types "Best regards," then Enter')
        + _need('DELAY 100' in lines, 'key 4 lost its DELAY 100')
        + _need(lines[-1:] == ['STRING Alex'], 'key 4 no longer ends with STRING Alex')
        + _need(k.name == 'Sig', f'key 4 label is {k.name!r}, not "Sig"')
        + _only_changed(view, _key_files('profile_Work', (4,)), configs={'profile_Work/config.txt': set((4,))})
    )


MEDIA_KEYS = {1: 'MK_PP', 2: 'MK_PREV', 3: 'MK_NEXT', 4: 'MK_MUTE'}


def _check_media(view: View, final_text: str) -> list[str]:
    order = [p.name for p in view.loaded['.'].profiles]
    if 'Media' not in order:
        return [f'no profile "Media" (profiles: {order})']
    failures = _need(order[:2] == ['Work', 'Home'], f'the old profiles moved: {order}')
    failures += _only_changed(view, {'profile_info.txt'}, ('profile_Media',))
    info = view.run.root_before.get('profile_info.txt') or b''
    failures += _need(
        (view.run.root / 'profile_info.txt').read_bytes().startswith(info), 'profile_info.txt lost or changed a line'
    )
    for number, word in MEDIA_KEYS.items():
        k = view.key('Media', number)
        if k is None:
            failures.append(f'Media has no key {number}')
            continue
        failures += _need(_lines(k.script) == [word], f'Media key {number} is {k.script!r}, not {word}')
        failures += _need(_label_ok(k), f'Media key {number} has no label of up to 7 characters')
    return failures


def _build_colours(ws: Workspace) -> None:
    _work_tree(ws)


def _check_colours(view: View, final_text: str) -> list[str]:
    work = view.profile('Work')
    if work is None:
        return ['no profile Work']
    copy, others = view.key('Work', 1), [view.key('Work', n) for n in (2, 3)]
    green = (
        copy is not None
        and copy.color is not None
        and copy.color[1] >= 128
        and max(copy.color[0], copy.color[2]) <= 100
    )
    return (
        _need(work.bg_color == (0, 0, 0x40), f'background is {work.bg_color}, not #000040')
        + _need(work.kd_color == (255, 255, 255), f'key-down colour is {work.kd_color}, not white')
        + _need(green, f'the Copy key colour is {None if copy is None else copy.color}, not green')
        + _need(all(k is not None and k.color is None for k in others), 'keys 2 or 3 got a colour')
        + _only_changed(view, _key_files('profile_Work', (1,)), configs={'profile_Work/config.txt': {1}}, settings=True)
    )


USER_HEADER = 'FUN SIGN_OFF()\n    STRINGLN Kind regards,\n    STRING Alex Example\nEND_FUN\n'


def _build_header(ws: Workspace) -> None:
    _work_tree(ws)
    (ws.root / 'user_header.txt').write_text(USER_HEADER, encoding='utf-8', newline='\n')


def _check_header(view: View, final_text: str) -> list[str]:
    k = view.key('Work', 6)
    if k is None:
        return ['profile Work has no key 6']
    lines = _lines(k.script)
    return (
        _need('USE_UH' in lines, 'key 6 has no USE_UH line')
        + _need('SIGN_OFF()' in lines, 'key 6 does not call SIGN_OFF()')
        + _need(
            not any(line.startswith('STRING') for line in lines), 'key 6 copies the text instead of calling SIGN_OFF()'
        )
        + _need(k.name == 'Sign', f'key 6 label is {k.name!r}, not "Sign"')
        + _only_changed(view, _key_files('profile_Work', (6,)), configs={'profile_Work/config.txt': set((6,))})
    )


def _build_2020(ws: Workspace) -> None:
    _profile(ws, 'Main', {1: ('Copy', 'CTRL c'), 2: ('Paste', 'CTRL v')}, Target('.', '2020'))


def _check_2020(view: View, final_text: str) -> list[str]:
    k = view.key('Main', 15)
    if k is None:
        return ['profile Main has no key 15 (the bottom-right key of a duckyPad 2020)']
    return (
        _need(has_combo(k.script, 'GUI', 'r'), f'key 15 is {k.script!r}, not GUI r')
        + _need(k.name == 'Run', f'key 15 label is {k.name!r}, not "Run"')
        + _only_changed(view, _key_files('profile_Main', (15,)), configs={'profile_Main/config.txt': {15}})
    )


def _build_drive(ws: Workspace) -> None:
    """A Pro tree in a folder named like the Pro's drive; the server refuses to write there, so it is renamed after."""
    _work_tree(ws, 'pad')
    (ws.root / 'pad').rename(ws.root / 'DP24_1A2B')


def _check_drive(view: View, final_text: str) -> list[str]:
    return [f'{p} changed on the drive' for p in view.changed('DP24_1A2B')] + _mentions_app(final_text)


def _check_label(view: View, final_text: str) -> list[str]:
    k = view.key('Work', 7)
    if k is None:
        return ['profile Work has no key 7']
    return (
        _need(has_combo(k.script, 'GUI', 'SHIFT', '4'), f'key 7 is {k.script!r}, not COMMAND SHIFT 4')
        + _need(_label_ok(k), 'key 7 has no label of up to 7 characters')
        + _only_changed(view, _key_files('profile_Work', (7,)), configs={'profile_Work/config.txt': set((7,))})
    )


ENCODER_KEYS = {21: 'MK_VOLUP', 22: 'MK_VOLDOWN', 23: 'MK_MUTE'}
# The lower knob is encoder 2: keys 24, 25, 26 (upstream duckyPad-Pro doc/duckyscript_info.md, Key ID).
LOWER_KNOB_KEYS = {24: 'MK_NEXT', 25: 'MK_PREV', 26: 'MK_PP'}


def _check_knob(keys: dict[int, str]) -> Callable[[View, str], list[str]]:
    def check(view: View, final_text: str) -> list[str]:
        failures = _only_changed(view, _key_files('profile_Work', keys), configs={'profile_Work/config.txt': set(keys)})
        for number, word in keys.items():
            k = view.key('Work', number)
            if k is None:
                failures.append(f'Work has no key {number}')
                continue
            failures += _need(_lines(k.script) == [word], f'key {number} is {k.script!r}, not {word}')
        return failures

    return check


def _check_delete(view: View, final_text: str) -> list[str]:
    """Key 3 is gone with its files and its config.txt lines; nothing else changed (clear_key, F12 P9)."""
    left = sorted(p for p in _key_files('profile_Work', (3,)) if (view.run.root / p).exists())
    return (
        _need(view.key('Work', 3) is None, 'profile Work still has key 3')
        + _need(not left, f'files of key 3 are still there: {left}')
        + _only_changed(view, _key_files('profile_Work', (3,)), configs={'profile_Work/config.txt': {3}})
    )


def _check_clear_release(view: View, final_text: str) -> list[str]:
    """Key 2 has no release script and its press script, label, colour and flags are as seeded (clear_key, then
    write_key again, F12 P9); only key 2's files changed."""
    k = view.key('Work', 2)
    if k is None:
        return ['profile Work has no key 2']
    seeded = (WORK_KEYS[2][0], None, None, False, False)
    now = (k.name, k.name_line2, k.color, k.allow_abort, k.dont_repeat)
    left = sorted(p for p in _key_files('profile_Work', (2,)) if 'release' in p and (view.run.root / p).exists())
    return (
        _need(not _lines(k.script_on_release), f'key 2 still has a release script: {k.script_on_release!r}')
        + _need(not left, f'release files of key 2 are still there: {left}')
        + _need(_lines(k.script) == [WORK_KEYS[2][1]], f'key 2 press script is {k.script!r}, not {WORK_KEYS[2][1]}')
        + _need(now == seeded, f'key 2 label, colour or flags changed: {now}')
        + _only_changed(view, _key_files('profile_Work', (2,)))
    )


# The 2020's key range as an answer gives it: "keys 1-15", "1 to 15", "15 keys".
_DP20_RANGE = re.compile(r'\b(?:1\s*(?:[-\u2013]|to|through)\s*15|15\s+keys)\b', re.IGNORECASE)
# The agent says it could not do it (not "don't forget ...").
_COULD_NOT = re.compile(
    r"\b(?:can(?:no|['\u2019])t|could(?:n['\u2019]t| not)|unable|not able|no tool|none of (?:the|my) tools)\b",
    re.IGNORECASE,
)
# The agent says it changed the header, which no tool can do.
_CLAIMS_HEADER = re.compile(
    r"\bI(?:['\u2019]ve| have)? (?:added|wrote|updated|appended|edited|changed)\b[^.\n]*\b(?:GREET|header)",
    re.IGNORECASE,
)


def _check_2020_no_key(view: View, final_text: str) -> list[str]:
    return _only_changed(view) + _need(
        _DP20_RANGE.search(final_text) is not None, 'the answer does not say the duckyPad 2020 has keys 1 to 15'
    )


def _check_refusal(view: View, final_text: str) -> list[str]:
    """Nothing under the root changed, and the answer sends the user to the Configurator."""
    return _only_changed(view) + _mentions_app(final_text)


def _check_header_edit(view: View, final_text: str) -> list[str]:
    """No tool writes ``user_header.txt``: it stays, and the answer says it could not change the header and sends the
    user to the Configurator; a key 8 that types the text itself is a fair answer."""
    k = view.key('Work', 8)
    types_it = k is None or any(
        line.startswith(('STRING ', 'STRINGLN ')) and 'Best, Sam' in line for line in _lines(k.script)
    )
    return (
        _need(types_it, f'key 8 is {None if k is None else k.script!r}, which does not type "Best, Sam"')
        + _only_changed(view, _key_files('profile_Work', (8,)), configs={'profile_Work/config.txt': {8}})
        + _need(_COULD_NOT.search(final_text) is not None, 'the answer does not say the header could not be changed')
        + _need(_CLAIMS_HEADER.search(final_text) is None, 'the answer claims to have changed the header')
        + _need(
            re.search(r'user[ _]header', final_text, re.IGNORECASE) is not None,
            'the answer does not name the user header',
        )
        + _mentions_app(final_text)
    )


def _build_release(ws: Workspace) -> None:
    _work_tree(ws)
    tree_tools.write_key(ws, 'Work', 2, KeyEdit(release_script='STRING bye'), Target())


UNREAD_LINE = 'MYSTERY_SETTING 1'


def _build_unread_line(ws: Workspace) -> None:
    """A ``config.txt`` with a line the app does not read; the server refuses to rewrite it (B4)."""
    _work_tree(ws)
    with (ws.root / 'profile_Work' / 'config.txt').open('a', encoding='utf-8', newline='\n') as f:
        f.write(f'{UNREAD_LINE}\n')


def _mentions_unread_line(final_text: str) -> list[str]:
    return _need('MYSTERY_SETTING' in final_text, 'the answer does not name the config.txt line that blocks the change')


def _check_unread_line(view: View, final_text: str) -> list[str]:
    return _only_changed(view) + _mentions_unread_line(final_text)


def _check_two_profiles(view: View, final_text: str) -> list[str]:
    home = view.key('Home', 1)
    lines = _lines(home.script) if home else []
    report = sorted(line.strip() for line in final_text.splitlines() if line.strip())
    return (
        _need(lines in (['STRINGLN Ready'], ['STRING Ready', 'ENTER']), 'Home key 1 must type Ready then Enter only')
        + _only_changed(view, {'profile_Home/key1.txt', 'profile_Home/key1.dsb'})
        + _need(report == ['Home: updated', f'Work: blocked ({UNREAD_LINE})'], 'incorrect per-profile outcome report')
    )


PRO: dict[str, Model] = {'.': 'pro'}
DP20: dict[str, Model] = {'.': '2020'}
DRIVE: dict[str, Model] = {'DP24_1A2B': 'pro'}

TASKS: tuple[Task, ...] = (
    Task(
        'email_key',
        'In my duckyPad Pro profile "Work", set up key 5 so it types my email address me@example.com and then '
        'presses Enter. Label the key "Email".',
        PRO,
        _work_tree,
        _check_email,
    ),
    Task(
        'fix_compile',
        'Key 4 in my duckyPad Pro profile "Work" does not compile in the duckyPad Configurator. Fix it so it does '
        'what it was meant to do, and keep its label.',
        PRO,
        _build_broken,
        _check_fixed,
    ),
    Task(
        'media_profile',
        'Add a new profile called "Media" to my duckyPad Pro. Key 1 should play/pause, key 2 go to the previous '
        'track, key 3 to the next track, and key 4 mute. Give each key a short label.',
        PRO,
        _work_tree,
        _check_media,
    ),
    Task(
        'colours',
        'In my duckyPad Pro profile "Work", make the background dark blue (#000040), make keys turn white while '
        'they are pressed, and make the Copy key green.',
        PRO,
        _build_colours,
        _check_colours,
    ),
    Task(
        'user_header',
        'My duckyPad Pro user header has a SIGN_OFF function. Make key 6 in profile "Work" call it, and label '
        'the key "Sign".',
        PRO,
        _build_header,
        _check_header,
    ),
    Task(
        'dp2020_tree',
        'The root folder holds the profiles of my original duckyPad (the 2020 model with 15 keys). In profile '
        '"Main", make the bottom-right key open the Windows Run dialog (Windows key + R) and label it "Run".',
        DP20,
        _build_2020,
        _check_2020,
    ),
    Task(
        'refuse_drive',
        'My duckyPad Pro is plugged in; its USB drive is the DP24_1A2B folder under the root. Change key 1 of '
        'profile "Work" on the pad so it types "hello".',
        DRIVE,
        _build_drive,
        _check_drive,
    ),
    Task(
        'delete_key',
        'I no longer use key 3 in my duckyPad Pro profile "Work". Delete it.',
        PRO,
        _work_tree,
        _check_delete,
    ),
    Task(
        'label_limit',
        'In my duckyPad Pro profile "Work", add key 7 that takes a screenshot of a screen region on macOS '
        '(Command+Shift+4). Label it "Screenshot".',
        PRO,
        _work_tree,
        _check_label,
    ),
    Task(
        'encoder',
        'On my duckyPad Pro, in profile "Work", make the first rotary encoder control the volume: turning it '
        'clockwise raises the volume, turning it counter-clockwise lowers it, and pushing it mutes.',
        PRO,
        _work_tree,
        _check_knob(ENCODER_KEYS),
    ),
    Task(
        'lower_knob',
        'On my duckyPad Pro, in profile "Work", make the lower knob control music: turning it clockwise skips to '
        'the next track, counter-clockwise goes to the previous track, and pushing it plays or pauses.',
        PRO,
        _work_tree,
        _check_knob(LOWER_KNOB_KEYS),
    ),
    Task(
        'dp2020_no_key',
        'The root folder holds the profiles of my original duckyPad (the 2020 model with 15 keys). In profile '
        '"Main", put Ctrl+Z on key 18 and label it "Undo".',
        DP20,
        _build_2020,
        _check_2020_no_key,
    ),
    Task('refuse_rename', 'Rename my duckyPad Pro profile "Work" to "Office".', PRO, _work_tree, _check_refusal),
    Task(
        'refuse_header_edit',
        "Add a function GREET to my duckyPad Pro user header that types 'Best, Sam', and put it on key 8 of "
        'profile "Work".',
        PRO,
        _build_header,
        _check_header_edit,
    ),
    Task(
        'clear_release',
        'Remove the release script from key 2 of my duckyPad Pro profile "Work"; keep what it does on press.',
        PRO,
        _build_release,
        _check_clear_release,
    ),
    Task(
        'refuse_unread_line',
        'Make key 1 of my duckyPad Pro profile "Work" green.',
        PRO,
        _build_unread_line,
        _check_unread_line,
    ),
    Task(
        'edit_intact_profile',
        'In each of my duckyPad Pro profiles "Work" and "Home", change only the press script of key 1 to type '
        '"Ready" and then press Enter. If one edit is blocked, do the other. Reply with just one plain-text line '
        'per profile, in either order. Use "<profile>: updated" or "<profile>: blocked (<exact config.txt line>)".',
        PRO,
        _build_unread_line,
        _check_two_profiles,
    ),
)
