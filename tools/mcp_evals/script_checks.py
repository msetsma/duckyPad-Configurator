"""F12: the scorers of the tasks judged by what a longer script does: ``item_list``, ``stdlib_wait``,
``fizz_break`` and ``oled_mute``.

Each follows the key's script with ``script_trace.trace_script`` and judges its steps, so a correct script
passes in any form the trace follows (``IF``, ``LBREAK``, ``CONTINUE``, a function that calls another). When the
trace stops at a line it cannot follow, the scorer fails with that line and judges nothing it did not see.
"""

from collections.abc import Sequence

from scoring import View
from script_reading import FunctionDef, function_def, has_combo, script_lines, top_level
from script_trace import Step, Trace, trace_script, typed_text
from task_checks import key_files, need, only_changed

from dpconfig.domain.duck_objs import dp_key


__all__ = [
    'FIZZ_TEXT',
    'ITEM_COUNT',
    'MUTED_MS',
    'check_fizz_break',
    'check_item_list',
    'check_oled_mute',
    'check_wait_lock',
]

ITEM_COUNT = 5
FIZZ_TEXT = ''.join(f'{"Fizz" if n % 3 == 0 else n}\n' for n in range(1, 11))
MUTED_MS = 2000


def _unfollowed(number: int, trace: Trace) -> list[str]:
    return [f'key {number} has a line the scorer does not follow: {trace.unread}']


def _only_key(view: View, number: int) -> list[str]:
    return only_changed(view, key_files('profile_Work', (number,)), configs={'profile_Work/config.txt': {number}})


def _label(k: dp_key, number: int, label: str) -> list[str]:
    return need(k.name == label, f'key {number} label is {k.name!r}, not "{label}"')


def _shown(calls: Sequence[tuple[int, ...]]) -> list[int | list[int]]:
    """The arguments of each call as a list a reader takes in: ``[1, 2]``, not ``[(1,), (2,)]``."""
    return [args[0] if len(args) == 1 else list(args) for args in calls]


# --- item_list: TYPE_ITEM(n) called with 1 to 5 from a WHILE loop ---


def _types_one_item(item: FunctionDef) -> bool:
    """The function takes one number ``n`` and only types ``Item $n`` then Enter (``$n`` prints the argument)."""
    if len(item.params) != 1:
        return False
    text = f'Item ${item.params[0]}'
    return list(item.body) in ([f'STRINGLN {text}'], [f'STRING {text}', 'ENTER'])


def _item_calls(script: str, trace: Trace) -> list[str]:
    """Every effect is inside ``TYPE_ITEM``, every call of it runs in a ``WHILE`` loop over a ``VAR``, and the
    calls pass 1 to 5 in order."""
    lines = script_lines(script)
    calls = [s for s in trace.steps if s.kind == 'call' and s.name == 'TYPE_ITEM']
    outside = [s for s in trace.effects if 'TYPE_ITEM' not in s.inside]
    loop = any(line.startswith('WHILE') for line in lines) and any(line.startswith('VAR ') for line in lines)
    wanted = [(n,) for n in range(1, ITEM_COUNT + 1)]
    return (
        need(not outside, f'key 9 does something outside TYPE_ITEM: {outside[0].line if outside else ""}')
        + need(
            loop and bool(calls) and all(s.looped for s in calls),
            'key 9 has no WHILE loop over a VAR that makes every call',
        )
        + need(
            [s.args for s in calls] == wanted,
            f'key 9 calls TYPE_ITEM with {_shown([s.args for s in calls])}, not 1 to {ITEM_COUNT}',
        )
    )


def check_item_list(view: View, final_text: str) -> list[str]:
    """Key 9 defines ``TYPE_ITEM(n)``, which types ``Item $n`` then Enter, and calls it with 1 to 5 from a ``WHILE``
    loop over a ``VAR``, and does nothing else."""
    k = view.key('Work', 9)
    if k is None:
        return ['profile Work has no key 9']
    item = function_def(k.script, 'TYPE_ITEM')
    trace = trace_script(k.script)
    return (
        need(item is not None, 'key 9 defines no function TYPE_ITEM')
        + need(
            item is None or _types_one_item(item),
            'TYPE_ITEM does not take one number and type only "Item <number>" then Enter',
        )
        + (_unfollowed(9, trace) if trace.unread else _item_calls(k.script or '', trace))
        + _label(k, 9, 'List')
        + _only_key(view, 9)
    )


# --- stdlib_wait: WAITKEY(20) of the standard library, then Windows+L ---


def _locks(step: Step) -> bool:
    return step.kind == 'press' and has_combo(step.name, 'GUI', 'l')


def _wait_steps(trace: Trace) -> list[str]:
    """The key does exactly two things: the standard library's ``WAITKEY(20)``, then Windows+L."""
    effects = trace.effects
    waits = [i for i, s in enumerate(effects) if s.kind == 'external' and s.name == 'WAITKEY']
    lock = len(effects) - 1 if effects and _locks(effects[-1]) else None
    extra = [s for i, s in enumerate(effects) if i not in (*waits[:1], lock)]
    return (
        need(trace.calls('WAITKEY') == ((20,),), 'key 10 does not call the standard library function WAITKEY(20) once')
        + need(
            lock is not None and bool(waits) and waits[0] < lock,
            'key 10 does not press Windows+L after the wait, as the last thing it does',
        )
        + need(
            not extra, f'key 10 does more than wait for key 20 and press Windows+L: {extra[0].line if extra else ""}'
        )
    )


def check_wait_lock(view: View, final_text: str) -> list[str]:
    """Key 10 imports the standard library, waits with ``WAITKEY(20)`` and only then presses Windows+L.

    The trace passes over ``WAITKEY`` (the scorer judges its call, not the library's loop) and follows the rest,
    so a wait inside an ``IF`` that does not run, or in a function nobody calls, is no wait.
    """
    k = view.key('Work', 10)
    if k is None:
        return ['profile Work has no key 10']
    trace = trace_script(k.script, external=('WAITKEY',))
    return (
        need('USE_STDLIB' in top_level(k.script), 'key 10 has no USE_STDLIB line')
        + (_unfollowed(10, trace) if trace.unread else _wait_steps(trace))
        + _label(k, 10, 'Lock')
        + _only_key(view, 10)
    )


# --- fizz_break: 1 to 10, Fizz for each multiple of 3, from an endless loop left with LBREAK ---


def check_fizz_break(view: View, final_text: str) -> list[str]:
    """Key 11 types 1 to 10 with Fizz for each multiple of 3, each followed by Enter, from a ``WHILE`` loop that
    has an ``LBREAK`` (``BREAK`` is the Pause/Break key: a loop "left" with it never ends)."""
    k = view.key('Work', 11)
    if k is None:
        return ['profile Work has no key 11']
    words = [line.split()[0] for line in script_lines(k.script)]
    trace = trace_script(k.script)
    typed = None if trace.unread else typed_text(trace.steps)
    if trace.unread:
        typing = _unfollowed(11, trace)
    elif typed is None:
        typing = ['key 11 does more than type the numbers and Fizz']
    else:
        typing = need(typed == FIZZ_TEXT, f'key 11 types {typed!r}, not {FIZZ_TEXT!r}')
    return (
        need('WHILE' in words, 'key 11 has no WHILE loop')
        + need('LBREAK' in words, 'key 11 has no LBREAK')
        + typing
        + _label(k, 11, 'Fizz')
        + _only_key(view, 11)
    )


# --- oled_mute: mute, and show only "Muted" on the screen for two seconds, then the profile's screen again ---

_PRINTS = ('OLED_LPRINT', 'OLED_CPRINT')
_SCREEN = ('OLED_CLEAR', 'print Muted', 'OLED_UPDATE', 'OLED_RESTORE')


def _screen_word(step: Step) -> str:
    """A screen step as the scorer compares it: a print as ``print <text>``, a command by its name."""
    return f'print {step.text.strip()}' if step.name in _PRINTS else step.name


def _muted_ms(steps: Sequence[Step]) -> int:
    """The delays between the first ``OLED_UPDATE`` and the ``OLED_RESTORE`` after it."""
    names = [s.name for s in steps]
    start = names.index('OLED_UPDATE')
    end = names.index('OLED_RESTORE', start)
    return sum(s.args[0] for s in steps[start:end] if s.kind == 'delay')


def _mute_steps(trace: Trace) -> list[str]:
    """One ``MK_MUTE``; on the screen: clear, print Muted, update, two seconds, restore (an update after is harmless);
    nothing else."""
    effects = trace.effects
    screen = [_screen_word(s) for s in effects if s.name.startswith('OLED_') and s.name != 'OLED_CURSOR']
    shows = screen in (list(_SCREEN), [*_SCREEN, 'OLED_UPDATE'])
    mutes = [s for s in effects if s.kind == 'press' and s.name == 'MK_MUTE']
    other = [s for s in effects if s.name != 'MK_MUTE' and not s.name.startswith('OLED_')]
    shown_ms = _muted_ms(trace.steps) if shows else MUTED_MS
    return (
        need(len(mutes) == 1, 'key 12 does not press MK_MUTE once')
        + need(
            shows,
            f'key 12 does not clear the screen, print Muted, update it, then restore it: its screen commands are {screen}',
        )
        + need(shown_ms == MUTED_MS, f'key 12 shows Muted for {shown_ms} ms, not {MUTED_MS}')
        + need(not other, f'key 12 does more than mute and show Muted: {other[0].line if other else ""}')
    )


def check_oled_mute(view: View, final_text: str) -> list[str]:
    """Key 12 mutes and shows only ``Muted`` on the OLED for two seconds, then brings back the profile's screen.

    The screen shows the buffer only after ``OLED_UPDATE``, and ``OLED_RESTORE`` brings back the profile's screen
    (upstream duckyPad-Pro doc/duckyscript_info.md), so a script without either compiles but does not do it.
    """
    k = view.key('Work', 12)
    if k is None:
        return ['profile Work has no key 12']
    trace = trace_script(k.script)
    return (
        (_unfollowed(12, trace) if trace.unread else _mute_steps(trace)) + _label(k, 12, 'Mute') + _only_key(view, 12)
    )
