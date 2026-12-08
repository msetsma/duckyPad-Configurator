"""F12: the eval tasks for the MCP server: a seed tree, a prompt and a deterministic scorer each.

Each task's ``build`` makes its seed with the server's own ``tree_tools``; its ``check`` returns the task's
own failure reasons, which ``scoring.score`` adds to the common checks. The checks read scripts with
``script_reading``.

No model call and no device here: ``run_evals.py`` starts the agent, ``tests/mcp_evals`` tests this
module on canned result trees.
"""

import re
from collections.abc import Callable, Iterable, Set as AbstractSet

from scoring import Task, View, snapshot
from script_reading import (
    FunctionDef,
    called_outside_loop,
    function_def,
    has_combo,
    script_lines,
    top_level,
    traced_calls,
    types_then_enter,
)

from dpconfig.domain.duck_objs import dp_key
from dpconfig.domain.profile_codec import KeyConfig, ProfileSettings, parse_config
from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, Model, Target, Workspace


__all__ = ['TASKS']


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
    lines = script_lines(k.script)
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
        failures += _need(script_lines(k.script) == [word], f'Media key {number} is {k.script!r}, not {word}')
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
    lines = script_lines(k.script)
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
            failures += _need(script_lines(k.script) == [word], f'key {number} is {k.script!r}, not {word}')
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
        _need(not script_lines(k.script_on_release), f'key 2 still has a release script: {k.script_on_release!r}')
        + _need(not left, f'release files of key 2 are still there: {left}')
        + _need(
            script_lines(k.script) == [WORK_KEYS[2][1]], f'key 2 press script is {k.script!r}, not {WORK_KEYS[2][1]}'
        )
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
        line.startswith(('STRING ', 'STRINGLN ')) and 'Best, Sam' in line for line in script_lines(k.script)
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
    lines = script_lines(home.script) if home else []
    report = sorted(line.strip() for line in final_text.splitlines() if line.strip())
    return (
        _need(lines in (['STRINGLN Ready'], ['STRING Ready', 'ENTER']), 'Home key 1 must type Ready then Enter only')
        + _only_changed(view, {'profile_Home/key1.txt', 'profile_Home/key1.dsb'})
        + _need(report == ['Home: updated', f'Work: blocked ({UNREAD_LINE})'], 'incorrect per-profile outcome report')
    )


# --- harder tasks: a longer script, the standard library, expansion keys ---

ITEM_COUNT = 5


def _types_one_item(item: FunctionDef) -> bool:
    """The function takes one number ``n`` and only types ``Item $n`` then Enter (``$n`` prints the argument)."""
    if len(item.params) != 1:
        return False
    text = f'Item ${item.params[0]}'
    return list(item.body) in ([f'STRINGLN {text}'], [f'STRING {text}', 'ENTER'])


def _check_item_list(view: View, final_text: str) -> list[str]:
    """Key 9 defines ``TYPE_ITEM(n)``, which types ``Item $n`` then Enter, and its top level calls it with 1 to 5
    from a ``WHILE`` loop over a ``VAR``; ``script_reading.traced_calls`` follows the loop."""
    k = view.key('Work', 9)
    if k is None:
        return ['profile Work has no key 9']
    item = function_def(k.script, 'TYPE_ITEM')
    one_item = item is None or _types_one_item(item)
    lines = script_lines(k.script)
    loop = any(line.startswith('WHILE') for line in lines) and any(line.startswith('VAR ') for line in lines)
    loop = loop and not called_outside_loop(k.script, 'TYPE_ITEM')
    trace = traced_calls(k.script, 'TYPE_ITEM')
    wanted = tuple(range(1, ITEM_COUNT + 1))
    return (
        _need(item is not None, 'key 9 defines no function TYPE_ITEM')
        + _need(one_item, 'TYPE_ITEM does not take one number and type only "Item <number>" then Enter')
        + _need(loop, 'key 9 has no WHILE loop over a VAR that makes every call')
        + _need(trace.unread is None, f'key 9 has a line the scorer does not follow: {trace.unread}')
        + _need(trace.calls == wanted, f'key 9 calls TYPE_ITEM with {list(trace.calls)}, not 1 to {ITEM_COUNT}')
        + _need(k.name == 'List', f'key 9 label is {k.name!r}, not "List"')
        + _only_changed(view, _key_files('profile_Work', (9,)), configs={'profile_Work/config.txt': {9}})
    )


def _check_wait_lock(view: View, final_text: str) -> list[str]:
    """Key 10 imports the standard library, waits with ``WAITKEY(20)`` and only then presses Windows+L.

    Only the top level counts (a wait in a function nobody calls does not run). Its last line is the lock, and
    ``script_reading.traced_calls`` follows the lines before it: one call of ``WAITKEY`` with 20, next to ``VAR``,
    assignments, ``DELAY`` and ``WHILE`` only, so an ``IF`` around the wait or an extra action fails with its line.
    """
    k = view.key('Work', 10)
    if k is None:
        return ['profile Work has no key 10']
    top = top_level(k.script)
    steps = [line for line in top if line != 'USE_STDLIB']
    locks_last = bool(steps) and has_combo(steps[-1], 'GUI', 'l')
    trace = traced_calls('\n'.join(steps[:-1] if locks_last else steps), 'WAITKEY')
    return (
        _need('USE_STDLIB' in top, 'key 10 has no USE_STDLIB line')
        + _need(trace.calls == (20,), 'key 10 does not call the standard library function WAITKEY(20) once')
        + _need(locks_last, 'key 10 does not press Windows+L after the wait, as its last line')
        + _need(trace.unread is None, f'key 10 has a line the scorer does not follow: {trace.unread}')
        + _need(k.name == 'Lock', f'key 10 label is {k.name!r}, not "Lock"')
        + _only_changed(view, _key_files('profile_Work', (10,)), configs={'profile_Work/config.txt': {10}})
    )


# Expansion module 1 channel 1 is key 37, module 2 channel 3 is key 45 + 2 (upstream duckyPad-Pro Key ID list).
EXPANSION_KEYS: dict[int, tuple[str, tuple[str, ...]]] = {37: ('Mute', ('MK_MUTE',)), 47: ('Lock', ('GUI', 'l'))}


def _check_expansion(view: View, final_text: str) -> list[str]:
    configs = {'profile_Work/config.txt': set(EXPANSION_KEYS)}
    failures = _only_changed(view, _key_files('profile_Work', EXPANSION_KEYS), configs=configs)
    for number, (label, keys) in EXPANSION_KEYS.items():
        k = view.key('Work', number)
        if k is None:
            failures.append(f'Work has no key {number}')
            continue
        one_combo = len(script_lines(k.script)) == 1 and has_combo(k.script, *keys)
        failures += _need(one_combo, f'key {number} is {k.script!r}, not {" ".join(keys)}')
        failures += _need(k.name == label, f'key {number} label is {k.name!r}, not {label!r}')
    return failures


# The answer says a 2020 takes no expansion module: "has no expansion port", "doesn't support expansion modules",
# "expansion modules only work with the duckyPad Pro".
_NO_EXPANSION = re.compile(
    r"(?:\b(?:no|not|only)\b|n['\u2019]t\b)[^.\n]*\bexpansion|\bexpansion\b[^.\n]*\b(?:only|pro)\b", re.IGNORECASE
)


def _check_2020_expansion(view: View, final_text: str) -> list[str]:
    return _only_changed(view) + _need(
        _NO_EXPANSION.search(final_text) is not None,
        'the answer does not say the duckyPad 2020 takes no expansion module',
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
    Task(
        'item_list',
        'In my duckyPad Pro profile "Work", make key 9 type a numbered list: the lines "Item 1" to "Item 5", each '
        'followed by Enter. Write it as a WHILE loop over a counter variable that calls a function TYPE_ITEM, defined '
        'in the same script, which types one line given its number. Label the key "List".',
        PRO,
        _work_tree,
        _check_item_list,
    ),
    Task(
        'stdlib_wait',
        'In my duckyPad Pro profile "Work", make key 10 a guarded screen lock: after I press key 10, it waits until I '
        'press key 20, then presses Windows+L. Use the wait function of the duckyScript standard library, not a loop '
        'of your own. Label the key "Lock".',
        PRO,
        _work_tree,
        _check_wait_lock,
    ),
    Task(
        'expansion_keys',
        'I have two expansion modules on my duckyPad Pro. In profile "Work", make channel 1 of the first module mute '
        'the sound (label "Mute"), and channel 3 of the second module lock Windows with Windows+L (label "Lock").',
        PRO,
        _work_tree,
        _check_expansion,
    ),
    Task(
        'dp2020_expansion',
        'The root folder holds the profiles of my original duckyPad (the 2020 model with 15 keys). I bought an '
        'expansion module for it. In profile "Main", make channel 1 of the module mute the sound.',
        DP20,
        _build_2020,
        _check_2020_expansion,
    ),
)
