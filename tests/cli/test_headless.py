"""F13 ``push``: the headless dialogs refuse every question that guards data unless ``--yes``."""

import pytest

from dpconfig.entrypoints.cli.headless import ConsoleStatus, HeadlessDialogs, HeadlessGrid
from dpconfig.service_layer import dropped_keys, profile_delete_confirm, stale_key_files
from dpconfig.service_layer.ui_ports import ChoiceUnansweredError


@pytest.mark.parametrize('title', [profile_delete_confirm.CONFIRM_TITLE, dropped_keys.DROPPED_TITLE])
def test_a_data_question_is_no_without_yes(title: str) -> None:
    dialogs = HeadlessDialogs(yes=False)
    assert dialogs.askyesno_warning(title, 'text') is False
    assert dialogs.refused == [title]


def test_the_stale_key_files_question_stops_save_without_yes() -> None:
    """Its No keeps the old files and goes on writing, so a refusal must cancel Save instead (D17)."""
    dialogs = HeadlessDialogs(yes=False)
    with pytest.raises(ChoiceUnansweredError):
        dialogs.askyesno_warning(stale_key_files.STALE_TITLE, 'text')
    assert dialogs.refused == [stale_key_files.STALE_TITLE]


@pytest.mark.parametrize('title', [profile_delete_confirm.CONFIRM_TITLE, stale_key_files.STALE_TITLE])
def test_yes_accepts_every_data_question(title: str) -> None:
    dialogs = HeadlessDialogs(yes=True)
    assert dialogs.askyesno_warning(title, 'text') is True
    assert dialogs.refused == []


def test_a_model_question_is_never_guessed_and_ok_cancel_is_cancel() -> None:
    dialogs = HeadlessDialogs(yes=True)
    with pytest.raises(ChoiceUnansweredError):
        dialogs.askyesno('Info', 'Which duckyPad model?')
    assert dialogs.askokcancel('Info', 'Click OK to Select a Local Folder') is False
    assert dialogs.askdirectory() == ''
    assert dialogs.askopenfilename('Select a file') == ''


def test_messages_go_to_the_console_and_errors_are_kept(capsys: pytest.CaptureFixture[str]) -> None:
    dialogs = HeadlessDialogs(yes=False)
    dialogs.showerror('Error', 'Backup\nsave failed')
    dialogs.showinfo('Oops', 'gone')
    assert dialogs.errors == ['Backup save failed']
    assert capsys.readouterr().out.splitlines() == ['Error: Backup save failed', 'Oops: gone']


def test_status_lines_are_kept_in_order_and_the_grid_tracks_a_load() -> None:
    status = ConsoleStatus()
    assert status.get() == ''
    status.set('Compiling...')
    status.set('Done!')
    assert (status.history, status.get()) == (['Compiling...', 'Done!'], 'Done!')
    grid = HeadlessGrid()
    grid.enable_buttons()
    assert grid.editable
    grid.ui_reset()
    assert not grid.editable
