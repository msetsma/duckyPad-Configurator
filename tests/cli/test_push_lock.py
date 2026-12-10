"""B185: ``push`` holds the one-core lock from before its first device step until it ends, as ``flash`` does.

A running core of the new app holds that lock for its whole life; while it does, ``push`` refuses before
it scans, reads or writes a duckyPad, writes no backup, and exits non-zero. Over the record fakes only.
"""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from profile_support import TREES

from cli.push_fakes import FakeLock, FakePad, pad_info
from dpconfig.entrypoints.cli import __main__ as cli
from dpconfig.entrypoints.cli.push import PushAdapters, PushError, PushRequest, push
from dpconfig.service_layer.flash import OTHER_SESSION_TEXT


def _pro(tmp_path: Path, *, held_elsewhere: bool = False) -> FakePad:
    card = shutil.copytree(TREES / 'pro_typical', tmp_path / 'card')
    return FakePad(tmp_path=tmp_path, card=card, scan=[pad_info()], lock_held_elsewhere=held_elsewhere)


def _folder(tmp_path: Path) -> Path:
    return shutil.copytree(TREES / 'pro_typical', tmp_path / 'folder')


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()}


def _one_log(pad: FakePad) -> PushAdapters:
    """The pad's adapters with the lock's calls in ``pad.calls``, so their order against the device calls shows."""
    return replace(pad.adapters(), lock=lambda: FakeLock(pad.lock_held_elsewhere, pad.calls))


def test_push_takes_the_lock_before_the_scan_and_releases_it_after_the_save(tmp_path: Path) -> None:
    pad = _pro(tmp_path)

    outcome = push(PushRequest(folder=str(_folder(tmp_path)), profile='Media'), _one_log(pad))

    assert outcome.ok, outcome
    assert pad.calls[:2] == ['lock', 'scan']
    assert pad.calls[-2:] == ['show_profile:Media', 'unlock']
    assert pad.calls.count('lock') == 1


def test_push_refuses_while_another_session_holds_the_lock_and_touches_nothing(tmp_path: Path) -> None:
    pad = _pro(tmp_path, held_elsewhere=True)
    folder = _folder(tmp_path)
    (folder / 'profile_Coding' / 'key2.txt').write_text('STRING pushed\n', encoding='utf-8')
    card_before = _tree(pad.card)

    with pytest.raises(PushError, match='another Configurator session'):
        push(PushRequest(folder=str(folder), yes=True), _one_log(pad))

    assert pad.calls == ['lock', 'unlock']
    assert _tree(pad.card) == card_before
    assert not (tmp_path / 'backups').exists()


def test_push_releases_the_lock_after_a_refused_question(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    shutil.rmtree(folder / 'profile_Gaming')
    (folder / 'profile_info.txt').write_text('1 Coding\n2 Media\n', encoding='utf-8')

    outcome = push(PushRequest(folder=str(folder)), pad.adapters())

    assert not outcome.ok
    assert pad.lock_calls == ['lock', 'unlock']


def test_push_releases_the_lock_when_a_step_raises(tmp_path: Path) -> None:
    pad = _pro(tmp_path)

    def broken_stdlib(session: object) -> None:
        del session
        raise RuntimeError('stdlib broke')

    adapters = replace(pad.adapters(), load_stdlib=broken_stdlib)
    with pytest.raises(RuntimeError, match='stdlib broke'):
        push(PushRequest(folder=str(_folder(tmp_path))), adapters)

    assert pad.lock_calls == ['lock', 'unlock']


def test_a_request_that_cannot_start_never_takes_the_lock(tmp_path: Path) -> None:
    pad = _pro(tmp_path)

    with pytest.raises(PushError):
        push(PushRequest(folder=str(_folder(tmp_path)), profile='Nope'), pad.adapters())

    assert pad.lock_calls == []
    assert pad.calls == []


def test_push_to_a_folder_also_takes_the_lock(tmp_path: Path) -> None:
    """The core's local-folder mode saves to folders as well, and Save writes the shared backup folder."""
    pad = _pro(tmp_path, held_elsewhere=True)
    target = shutil.copytree(TREES / 'pro_typical', tmp_path / 'target')
    before = _tree(target)

    request = PushRequest(folder=str(_folder(tmp_path)), to_folder=str(target), model='pro', yes=True)
    with pytest.raises(PushError, match='another Configurator session'):
        push(request, pad.adapters())

    assert _tree(target) == before
    assert pad.lock_calls == ['lock', 'unlock']


def test_the_command_line_exits_2_and_names_the_other_session(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pad = _pro(tmp_path, held_elsewhere=True)

    assert cli.run(['push', str(_folder(tmp_path)), '--yes'], pad.adapters()) == cli.EXIT_BAD_REQUEST

    assert f'push: {OTHER_SESSION_TEXT}' in capsys.readouterr().out
    assert pad.calls == []
