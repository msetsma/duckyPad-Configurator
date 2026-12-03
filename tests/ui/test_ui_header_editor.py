"""Step 7.8: ``ui_header_editor``, the "Edit Headers" window, on a real (withdrawn) Tk root.

Each test queues a driver with ``after`` (``dialog_driver.driving``, which
always closes the window) that acts on the open window while
``open_header_editor`` blocks in ``wait_window``: it reads the text box, types,
presses Save & Close or Escape, or Fetch Latest. Dialogs, the folder browser, the
script re-check and the stdlib fetch are fakes. The header window has no widget-tree snapshot: goldens are per
platform and only Windows could be generated for this slice.
"""

import sys
import tkinter
from collections.abc import Callable
from dataclasses import dataclass, field

import pytest
from dialog_driver import driving

from dpconfig.adapters.ds_stdlib import stdlib_fetch_result
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.entrypoints.tk import web_links
from dpconfig.entrypoints.tk.ui_header_editor import (
    CHECK_DELAY_MS,
    HeaderEditor,
    HeaderEditorDeps,
    color_header_button,
    open_header_editor,
)
from dpconfig.entrypoints.tk.ui_pending_edits import store_open_header
from dpconfig.entrypoints.tk.ui_theme import Theme
from dpconfig.entrypoints.tk.ui_widgets import RIGHT_CLICK_MENU, RIGHT_CLICK_SEQUENCES


pytestmark = pytest.mark.gui

THEME = Theme.detect(is_dark=False, platform=sys.platform)
STDLIB_PATH = 'C:/stdlib'
EDIT_EVENTS = ('<KeyRelease>', '<<Paste>>', '<<Cut>>', '<<Undo>>', '<<Redo>>')


@dataclass(frozen=True)
class Recorder:
    """The fakes the window calls: Yes/No answers, folders opened, script re-checks, questions asked, fetches started."""

    answers: list[bool] = field(default_factory=list)
    questions: list[tuple[str | None, str | None]] = field(default_factory=list)
    opened: list[str] = field(default_factory=list)
    rechecks: list[None] = field(default_factory=list)
    fetches: list[Callable[[stdlib_fetch_result], object]] = field(default_factory=list)

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        self.questions.append((title, message))
        return self.answers.pop(0)

    def deps(self) -> HeaderEditorDeps:
        return HeaderEditorDeps(
            dialogs=self,
            stdlib_path=STDLIB_PATH,
            open_folder=self.opened.append,
            fetch_stdlib=self.fetches.append,
            recheck_script=lambda: self.rechecks.append(None),
            theme=THEME,
            scale=1.0,
        )


def _descendants(widget: tkinter.Misc) -> list[tkinter.Misc]:
    found: list[tkinter.Misc] = []
    for child in widget.winfo_children():
        found.extend([child, *_descendants(child)])
    return found


def _button(window: tkinter.Misc, text: str) -> tkinter.Button:
    return next(w for w in _descendants(window) if isinstance(w, tkinter.Button) and w.cget('text') == text)


def _textbox(window: tkinter.Misc) -> tkinter.Text:
    return next(w for w in _descendants(window) if isinstance(w, tkinter.Text))


def _status(window: tkinter.Misc) -> tkinter.Label:
    """The compile-result label: the User Header frame's label that is not the "To include" line."""
    frame = _textbox(window).master
    assert frame is not None
    return next(
        child
        for child in frame.winfo_children()
        if isinstance(child, tkinter.Label) and not str(child.cget('text')).startswith('To include')
    )


def _pending(root: tkinter.Misc) -> set[str]:
    """The ids of every pending ``after`` callback."""
    return set(root.tk.splitlist(root.tk.call('after', 'info')))


def _menu_labels(menu: tkinter.Menu) -> list[str | None]:
    """Every entry's label in order, None for a separator."""
    last = menu.index('end')
    if last is None:
        return []
    return [
        None if menu.type(index) == 'separator' else str(menu.entrycget(index, 'label')) for index in range(last + 1)
    ]


def _set_text(box: tkinter.Text, text: str) -> None:
    box.delete('1.0', 'end')
    box.insert('1.0', text)


def _run(
    root: tkinter.Tk, settings: dp_global_settings, recorder: Recorder, act: Callable[[tkinter.Toplevel], None]
) -> None:
    """Open the window, run ``act`` on it from the event loop, close it whatever ``act`` did."""
    with driving(root, act):
        open_header_editor(root, settings, recorder.deps())


def test_window_shows_the_header_and_is_modal(tk_root: tkinter.Tk) -> None:
    settings = dp_global_settings(user_header_line_list=['DEFINE X 1', 'VAR $b = 2'], stdlib_line_list=[])
    seen: dict[str, object] = {}

    def act(window: tkinter.Toplevel) -> None:
        seen.update(
            title=window.title(),
            text=_textbox(window).get('1.0', 'end-1c'),
            modal=window.grab_current() is window,
            status=_status(window).cget('text'),
        )

    _run(tk_root, settings, Recorder(), act)
    assert seen == {
        'title': 'Edit Headers',
        'text': 'DEFINE X 1\nVAR $b = 2',
        'modal': True,
        'status': 'Code seems OK...',
    }


def test_save_and_close_stores_the_lines_and_rechecks(tk_root: tkinter.Tk) -> None:
    settings = dp_global_settings(user_header_line_list=[], stdlib_line_list=[])
    recorder = Recorder()
    closed: list[bool] = []

    def act(window: tkinter.Toplevel) -> None:
        _set_text(_textbox(window), 'VAR $x = 1\r\nVAR $y = 2\n')
        _button(window, 'Save & Close').invoke()
        closed.append(not window.winfo_exists())

    _run(tk_root, settings, recorder, act)
    assert settings.user_header_line_list == ['VAR $x = 1', 'VAR $y = 2', '']
    assert closed == [True]
    assert recorder.rechecks == [None]


def test_escape_stores_the_lines_and_closes(tk_root: tkinter.Tk) -> None:
    settings = dp_global_settings(user_header_line_list=['old'], stdlib_line_list=[])
    recorder = Recorder()
    closed: list[bool] = []

    def act(window: tkinter.Toplevel) -> None:
        box = _textbox(window)
        _set_text(box, 'VAR $esc = 3')
        box.focus_force()
        window.update()
        box.event_generate('<Escape>')
        closed.append(not window.winfo_exists())

    _run(tk_root, settings, recorder, act)
    assert settings.user_header_line_list == ['VAR $esc = 3']
    assert closed == [True]
    assert recorder.rechecks == [None]


def test_closing_without_saving_keeps_what_the_last_check_stored(tk_root: tkinter.Tk) -> None:
    """The window stores the text on open; an edit with no check after it is not stored."""
    settings = dp_global_settings(user_header_line_list=['kept'], stdlib_line_list=[])
    recorder = Recorder()

    def act(window: tkinter.Toplevel) -> None:
        _set_text(_textbox(window), 'not stored')

    _run(tk_root, settings, recorder, act)
    assert settings.user_header_line_list == ['kept']
    assert recorder.rechecks == []


def test_a_bad_line_is_shown_and_highlighted(tk_root: tkinter.Tk) -> None:
    settings = dp_global_settings(user_header_line_list=['DEFINE X 1', 'NOT_A_COMMAND'], stdlib_line_list=[])
    seen: dict[str, object] = {}
    colors: list[str] = []

    def act(window: tkinter.Toplevel) -> None:
        status = _status(window)
        ranges = _textbox(window).tag_ranges('error_highlight')
        seen.update(text=status.cget('text'), fg=str(status.cget('fg')), ranges=[str(index) for index in ranges])
        colors.extend(str(_textbox(window).tag_cget('error_highlight', name)) for name in ('foreground', 'background'))

    _run(tk_root, settings, Recorder(), act)
    assert seen == {'text': 'Unknown symbol "NOT_A_COMMAND"', 'fg': 'red', 'ranges': ['2.0', '3.0']}
    assert colors == ['black', 'yellow']


def test_an_edit_is_checked_once_after_the_delay(tk_root: tkinter.Tk) -> None:
    settings = dp_global_settings(user_header_line_list=['first'], stdlib_line_list=[])
    stored: list[list[str]] = []

    def act(window: tkinter.Toplevel) -> None:
        box = _textbox(window)
        _set_text(box, 'VAR $late = 1')
        box.event_generate('<<Redo>>')
        stored.append(list(settings.user_header_line_list))
        window.after(CHECK_DELAY_MS + 200, lambda: stored.append(list(settings.user_header_line_list)))
        window.after(CHECK_DELAY_MS + 300, window.destroy)

    def driver_with_wait(window: tkinter.Toplevel) -> None:
        act(window)
        window.wait_window()

    _run(tk_root, settings, Recorder(), driver_with_wait)
    assert stored == [['first'], ['VAR $late = 1']]


def test_a_new_edit_replaces_the_pending_check(tk_root: tkinter.Tk) -> None:
    window = tkinter.Toplevel(tk_root)
    box = tkinter.Text(window)
    status = tkinter.Label(window)
    editor = HeaderEditor(window, box, status, dp_global_settings(user_header_line_list=[], stdlib_line_list=[]))
    before = _pending(tk_root)
    editor.schedule_check(THEME)
    first = _pending(tk_root) - before
    editor.schedule_check(THEME)
    second = _pending(tk_root) - before
    assert len(first) == 1
    assert len(second) == 1
    assert first != second


def test_every_edit_event_schedules_a_check(tk_root: tkinter.Tk) -> None:
    """Typing, paste, cut, undo and redo each queue the delayed check (``<KeyRelease>`` is the typing path)."""
    settings = dp_global_settings(user_header_line_list=['VAR $a = 1'], stdlib_line_list=[])
    bound: dict[str, bool] = {}
    queued: list[bool] = []

    def act(window: tkinter.Toplevel) -> None:
        box = _textbox(window)
        bound.update({sequence: bool(box.bind(sequence)) for sequence in EDIT_EVENTS})
        box.focus_force()
        window.update()
        before = _pending(tk_root)
        box.event_generate('<KeyRelease>', keysym='a')
        queued.append(bool(_pending(tk_root) - before))

    _run(tk_root, settings, Recorder(), act)
    assert bound == dict.fromkeys(EDIT_EVENTS, True)
    assert queued == [True]


def test_text_box_has_the_right_click_menu(tk_root: tkinter.Tk) -> None:
    seen: dict[str, object] = {}

    def act(window: tkinter.Toplevel) -> None:
        box = _textbox(window)
        menus = [child for child in box.winfo_children() if isinstance(child, tkinter.Menu)]
        seen['menus'] = len(menus)
        seen['labels'] = _menu_labels(menus[0])
        seen['bound'] = [bool(box.bind(sequence)) for sequence in RIGHT_CLICK_SEQUENCES]

    _run(tk_root, dp_global_settings(user_header_line_list=[], stdlib_line_list=[]), Recorder(), act)
    assert seen == {
        'menus': 1,
        'labels': [None if entry is None else entry.label for entry in RIGHT_CLICK_MENU],
        'bound': [True] * len(RIGHT_CLICK_SEQUENCES),
    }


def test_stdlib_docs_button_opens_the_docs(tk_root: tkinter.Tk, monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[None] = []
    monkeypatch.setattr(web_links, 'open_stdlib_doc_url', lambda: opened.append(None))
    settings = dp_global_settings(user_header_line_list=[], stdlib_line_list=[])
    _run(tk_root, settings, Recorder(), lambda window: _button(window, 'StdLib Docs').invoke())
    assert opened == [None]


def _fetch_latest(window: tkinter.Misc) -> tkinter.Button:
    return _button(window, 'Fetch Latest')


def test_fetch_latest_leaves_the_window_usable_and_shows_the_result_later(tk_root: tkinter.Tk) -> None:
    """B20: the click only starts the fetch; the button is disabled until the result is shown, so it starts once."""
    recorder = Recorder(answers=[True, False])
    states: list[str] = []
    asked: list[int] = []

    def act(window: tkinter.Toplevel) -> None:
        button = _fetch_latest(window)
        for _ in range(2):
            button.invoke()
        states.append(str(button.cget('state')))
        recorder.fetches[0](stdlib_fetch_result.SUCCESS)
        asked.append(len(recorder.questions))
        window.update()
        states.append(str(button.cget('state')))
        button.invoke()
        recorder.fetches[1](stdlib_fetch_result.NETWORK_ERROR)
        window.update()

    _run(tk_root, dp_global_settings(user_header_line_list=[], stdlib_line_list=[]), recorder, act)
    assert states == ['disabled', 'normal']
    assert asked == [0]
    assert len(recorder.fetches) == 2
    assert recorder.questions == [
        ('Info', 'Fetch result: SUCCESS\n\nSee fetched file?'),
        ('Info', 'Fetch result: NETWORK_ERROR\n\nSee fetched file?'),
    ]
    assert recorder.opened == [STDLIB_PATH]


def test_b40_the_close_check_reads_the_open_window_during_a_fetch(tk_root: tkinter.Tk) -> None:
    """``ui_pending_edits`` finds the window by its title and its only text box, also while a fetch runs."""
    settings = dp_global_settings(user_header_line_list=['old'], stdlib_line_list=[])
    boxes: list[int] = []
    stored: list[list[str]] = []

    def act(window: tkinter.Toplevel) -> None:
        _fetch_latest(window).invoke()
        _set_text(_textbox(window), 'VAR $typed = 1')
        boxes.append(sum(isinstance(w, tkinter.Text) for w in _descendants(window)))
        store_open_header(tk_root, settings)
        stored.append(settings.user_header_line_list)

    _run(tk_root, settings, Recorder(), act)
    assert boxes == [1]
    assert stored == [['VAR $typed = 1']]


@pytest.mark.parametrize('is_closed_first', [True, False])
def test_a_window_closed_during_the_fetch_shows_nothing(tk_root: tkinter.Tk, is_closed_first: bool) -> None:
    """Closed before the result arrives, or between the result and its question."""
    recorder = Recorder()

    def act(window: tkinter.Toplevel) -> None:
        _fetch_latest(window).invoke()
        if is_closed_first:
            _button(window, 'Save & Close').invoke()
        recorder.fetches[0](stdlib_fetch_result.SUCCESS)
        if not is_closed_first:
            _button(window, 'Save & Close').invoke()
        tk_root.update()

    _run(tk_root, dp_global_settings(user_header_line_list=[], stdlib_line_list=[]), recorder, act)
    assert recorder.questions == []
    assert recorder.opened == []


@pytest.mark.parametrize(
    ('lines', 'platform', 'option', 'expected'),
    [
        (['VAR $a = 1'], 'win32', 'fg', THEME.ok),
        (['  ', ''], 'win32', 'fg', 'black'),
        ([], 'linux', 'fg', 'black'),
        (['x'], 'linux', 'fg', THEME.ok),
        (['x'], 'darwin', 'highlightbackground', THEME.ok),
        (['', ' '], 'darwin', 'highlightbackground', THEME.default_button_color),
    ],
)
def test_header_button_colour(tk_root: tkinter.Tk, lines: list[str], platform: str, option: str, expected: str) -> None:
    button = tkinter.Button(tk_root)
    color_header_button(button, lines, THEME, platform)
    assert str(button.cget(option)) == expected


def test_header_button_text_follows_a_dark_window(tk_root: tkinter.Tk) -> None:
    """B41: the plain colour was always black."""
    button = tkinter.Button(tk_root)
    color_header_button(button, [], Theme.detect(is_dark=True, platform=sys.platform), 'win32')
    assert str(button.cget('fg')) == 'white'
