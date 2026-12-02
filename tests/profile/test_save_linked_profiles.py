"""B108 (fixed): Save refuses, before it writes anything, when a profile folder of the target is a symlink or junction.

The sync follows such a link, so it would delete and overwrite files in the link's target. The real
``save_flow.save_click``, tree write, sync and device backup run against a local folder in ``tmp_path``.
"""

from pathlib import Path

import pytest
from app_state_support import make_session
from link_support import LINK_IDS, LINK_MAKERS, MakeLink, make_symlink
from save_fakes import GuiStub, SaveRun, make_save_run

from dpconfig.adapters import link_check
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer import file_sync, save_flow


@pytest.fixture(params=LINK_MAKERS, ids=LINK_IDS)
def make_link(request: pytest.FixtureRequest) -> MakeLink:
    return request.param


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    folder = tmp_path / 'outside'
    folder.mkdir()
    (folder / 'key1.txt').write_bytes(b'STRING mine\n')
    (folder / 'key9.txt').write_bytes(b'STRING mine too\n')
    (folder / 'state_dpp.sps').write_bytes(b'x')
    return folder


@pytest.fixture
def target(tmp_path: Path) -> Path:
    folder = tmp_path / 'target'
    folder.mkdir()
    return folder


def _content(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def _main_profile() -> dp_profile:
    profile = dp_profile()
    profile.name = 'Main'
    return profile


def _run(tmp_path: Path, gui: GuiStub, root_path: Path) -> SaveRun:
    device = DuckyPadDevice()
    device.device_type = device.dp24
    device.connection_type = device.local_dir
    state = make_session(device=device, profiles=[_main_profile()], root_path=str(root_path))
    return make_save_run(tmp_path, gui, state, apply_sync=file_sync.apply_sync)


@pytest.mark.parametrize('linked', ['profile_Main', 'profile_Old'], ids=['kept', 'removed'])
def test_linked_profile_folder_refuses_before_any_write(
    tmp_path: Path, make_link: MakeLink, outside: Path, target: Path, linked: str
) -> None:
    make_link(target / linked, outside)
    (target / 'profile_info.txt').write_bytes(b'1 Main\n')
    before = (_content(outside), _content(target))
    gui = GuiStub()
    _run(tmp_path, gui, target).save_click()
    assert gui.errors == [save_flow.linked_profiles_text((linked,), 'folder')]
    assert linked in gui.errors[0]
    assert gui.events == ['Save cancelled']
    assert (_content(outside), _content(target)) == before
    assert not (tmp_path / 'backups').exists()


def test_link_whose_target_is_gone_refuses_too(
    tmp_path: Path, make_link: MakeLink, outside: Path, target: Path
) -> None:
    make_link(target / 'profile_Main', outside)
    outside.rename(tmp_path / 'moved')
    gui = GuiStub()
    _run(tmp_path, gui, target).save_click()
    assert gui.errors == [save_flow.linked_profiles_text(('profile_Main',), 'folder')]


def test_save_works_again_once_the_link_is_a_folder(
    tmp_path: Path, make_link: MakeLink, outside: Path, target: Path
) -> None:
    link = target / 'profile_Main'
    make_link(link, outside)
    gui = GuiStub()
    run = _run(tmp_path, gui, target)
    run.save_click()
    if link.is_symlink():
        link.unlink()
    else:
        link.rmdir()
    link.mkdir()
    run.save_click()
    assert len(gui.errors) == 1
    assert gui.events[-1] == 'Done!'
    assert (link / 'config.txt').is_file()


def test_the_target_folder_itself_may_be_a_link(tmp_path: Path, make_link: MakeLink, target: Path) -> None:
    (target / 'profile_Main').mkdir()
    alias = tmp_path / 'alias'
    make_link(alias, target)
    gui = GuiStub()
    _run(tmp_path, gui, alias).save_click()
    assert gui.errors == []
    assert gui.events[-1] == 'Done!'
    assert (target / 'profile_Main' / 'config.txt').is_file()


def test_links_the_sync_never_enters_are_not_refused(
    tmp_path: Path, make_link: MakeLink, outside: Path, target: Path
) -> None:
    (target / 'profile_Main').mkdir()
    make_link(target / 'my_notes', outside)
    make_link(target / 'profile_Main' / 'extra', outside)
    before = _content(outside)
    gui = GuiStub()
    _run(tmp_path, gui, target).save_click()
    assert gui.errors == []
    assert gui.events[-1] == 'Done!'
    assert _content(outside) == before


def test_target_that_cannot_be_checked_refuses(tmp_path: Path, target: Path) -> None:
    def refuse(root: str) -> tuple[str, ...]:
        raise PermissionError(13, 'Access is denied', root)

    gui = GuiStub()
    _run(tmp_path, gui, target).with_deps(linked_profiles=refuse).save_click()
    assert len(gui.errors) == 1
    assert 'Access is denied' in gui.errors[0]
    assert gui.events == ['Save cancelled']
    assert not (tmp_path / 'backups').exists()


def test_linked_profile_dirs_lists_sorted_names(
    make_link: MakeLink, outside: Path, target: Path, tmp_path: Path
) -> None:
    for name in ('profile_b', 'PROFILE_A', 'keymaps', 'profile1_legacy', 'profile_keymaps'):
        make_link(target / name, outside)
    (target / 'profile_real').mkdir()
    (target / 'profile_info.txt').write_bytes(b'')
    assert link_check.linked_profile_dirs(str(target)) == ('PROFILE_A', 'profile_b')
    assert link_check.linked_profile_dirs(str(tmp_path / 'gone')) == ()
    assert link_check.linked_profile_dirs('') == ()


def test_a_linked_file_is_not_a_profile_folder(tmp_path: Path, target: Path) -> None:
    notes = tmp_path / 'notes.txt'
    notes.write_bytes(b'x')
    for name in ('profile_info.txt', 'profile_notes.txt'):
        make_symlink(target / name, notes)
    assert link_check.linked_profile_dirs(str(target)) == ()


def test_a_profile_info_link_whose_target_is_gone_is_not_a_profile_folder(tmp_path: Path, target: Path) -> None:
    for name in ('profile_info.txt', 'other'):
        make_symlink(target / name, tmp_path / 'gone.txt')
    assert link_check.linked_profile_dirs(str(target)) == ()


def test_text_cuts_a_long_list() -> None:
    names = tuple(f'profile_{index}' for index in range(15))
    text = save_flow.linked_profiles_text(names, 'folder')
    assert '- profile_11\n...and 3 more' in text
    assert 'profile_12' not in text
