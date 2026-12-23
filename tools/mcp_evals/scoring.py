"""F12: the eval harness's scorer: the run folder, the result trees loaded and compiled, and the common checks.

A run folder holds ``root/`` (the server's ``--root``) and ``outside/`` (files beside the root that no
call may change). ``seed`` builds a task's trees with the server's own ``tree_tools`` (so they are what
Save writes) and records what the scorer compares against. ``score`` loads the result with
``profile_store.load_tree``, compiles every key with the real compiler, checks that every file the run
changed is what the app's Save writes for it, adds the task's own checks and returns the failure
reasons; an empty list is a pass. The tasks are in ``eval_tasks``.
"""

import shutil
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from dpconfig.adapters import ds_stdlib, profile_store
from dpconfig.adapters.profile_store import LoadedTree, SaveHooks, SaveTarget
from dpconfig.adapters.shared import ext_lib_path
from dpconfig.domain.domain_errors import CompileError, ProfileLoadError, SaveError, ScriptTooLargeError
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.entrypoints.mcp_server.tree_tools import MODELS, Model, Workspace
from dpconfig.service_layer import compile_service


__all__ = ['APP_STDLIB_DIR', 'RunDir', 'Task', 'View', 'copy_stdlib', 'make_run_dir', 'score', 'seed', 'snapshot']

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
        except (OSError, ValueError, ProfileLoadError) as e:
            return [*failures, f'tree {tree!r} does not load: {e}']
        new = sorted(set(_report(loaded[tree])) - set(run.reports_before.get(tree, [])))
        failures += [f'{tree}: {line}' for line in new]
        failures += _compile_failures(run, loaded[tree], tree, model)
        failures += _save_failures(run, loaded[tree], tree, model)
    return failures + task.check(View(run, loaded, task.trees), final_text)
