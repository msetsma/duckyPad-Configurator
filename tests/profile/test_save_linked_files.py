"""B110 (fixed): Save refuses, before it writes anything, when a file it could write or delete in the target is a symlink.

``shutil.copy`` follows such a link, so it would overwrite the link's target. The real ``save_flow.save_click``, tree
write, sync and device backup run against a local folder in ``tmp_path``.
"""

from collections.abc import Sequence
from pathlib import Path

import pytest
from app_state_support import make_session
from link_support import make_symlink
from profile_support import add_blank_key
from save_fakes import GuiStub, SaveRun, make_save_run

from dpconfig.adapters import link_check, sync_scan
from dpconfig.adapters.load_report import LoadReport, SkippedPath, SkipReason
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.save_scope import SaveScope, make_save_scope
from dpconfig.domain.sync_plan import op_rel_path
from dpconfig.service_layer import file_sync, save_flow


OUTSIDE_TEXT = b'mine\n'


class YesGui(GuiStub):
    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        del message
        self.titles.append(('question', title))
        return True


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    path = tmp_path / 'outside.txt'
    path.write_bytes(OUTSIDE_TEXT)
    return path


@pytest.fixture
def target(tmp_path: Path) -> Path:
    folder = tmp_path / 'target'
    (folder / 'profile_Main').mkdir(parents=True)
    return folder


def _run(tmp_path: Path, gui: GuiStub, root_path: Path, protected: tuple[str, ...] = ()) -> SaveRun:
    """Save profile ``Main`` (a key in slot 1) and a header to ``root_path``; the load skipped ``protected``."""
    device = DuckyPadDevice()
    device.device_type = device.dp24
    device.connection_type = device.local_dir
    profile = dp_profile()
    profile.name = 'Main'
    add_blank_key(profile, 0)
    state = make_session(device=device, profiles=[profile], root_path=str(root_path))
    state.settings.user_header_line_list = ['VAR g = 1']
    skipped = tuple(SkippedPath(path, SkipReason.UNRECOGNIZED) for path in protected)
    state.skipped_on_load.loaded(LoadReport(skipped=skipped))
    return make_save_run(tmp_path, gui, state, apply_sync=file_sync.apply_sync)


def _assert_refused(tmp_path: Path, gui: GuiStub, text: str) -> None:
    assert gui.errors == [text]
    assert gui.events == ['Save cancelled']
    assert not (tmp_path / 'backups').exists()


@pytest.mark.parametrize(
    'linked',
    [
        'profile_info.txt',
        'user_header.txt',
        'profile_Main/config.txt',
        'profile_Main/key1.txt',
        'profile_Main/KEY1.dsb',
        'profile_Main/key1-release.dsb',
        'profile_Main/key7.txt',
        'profile_Main/state_dpp.sps',
        'profile_Old/notes.txt',
        'profile_Old/sub/deep.txt',
    ],
)
def test_linked_file_refuses_before_any_write(tmp_path: Path, outside: Path, target: Path, linked: str) -> None:
    link = target / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    make_symlink(link, outside)
    before = sorted(target.rglob('*'))
    gui = GuiStub()
    _run(tmp_path, gui, target).save_click()
    _assert_refused(tmp_path, gui, save_flow.linked_profiles_text((), 'folder', (linked,)))
    assert linked in gui.errors[0]
    assert outside.read_bytes() == OUTSIDE_TEXT
    assert sorted(target.rglob('*')) == before


def test_link_whose_target_is_gone_refuses_too(tmp_path: Path, target: Path) -> None:
    make_symlink(target / 'user_header.txt', tmp_path / 'gone.txt')
    gui = GuiStub()
    _run(tmp_path, gui, target).save_click()
    _assert_refused(tmp_path, gui, save_flow.linked_profiles_text((), 'folder', ('user_header.txt',)))


def test_one_dialog_names_linked_folders_and_files(tmp_path: Path, outside: Path, target: Path) -> None:
    make_symlink(target / 'profile_info.txt', outside)
    make_symlink(target / 'profile_Old', tmp_path / 'gone')
    gui = GuiStub()
    _run(tmp_path, gui, target).save_click()
    _assert_refused(tmp_path, gui, save_flow.linked_profiles_text(('profile_Old',), 'folder', ('profile_info.txt',)))
    assert 'with a real folder or file, then Save again.' in gui.errors[0]


def test_protected_key_file_blocks_once_the_model_has_that_key(tmp_path: Path, outside: Path, target: Path) -> None:
    make_symlink(target / 'profile_Main' / 'key2.txt', outside)
    gui = YesGui()
    run = _run(tmp_path, gui, target, protected=('profile_Main/key2.txt',))
    run.save_click()
    assert gui.events[-1] == 'Done!'
    add_blank_key(run.state.profiles[0], 1)
    run.save_click()
    assert gui.errors == [save_flow.linked_profiles_text((), 'folder', ('profile_Main/key2.txt',))]
    assert outside.read_bytes() == OUTSIDE_TEXT


@pytest.mark.parametrize('name', ['key7.dsb', 'state_dpp.sps'])
@pytest.mark.parametrize('folder', ['profile_Main', 'profile_main'])
def test_linked_file_blocks_in_a_skipped_folder_the_model_has(
    tmp_path: Path, outside: Path, target: Path, folder: str, name: str
) -> None:
    """Save may ask to delete any key file there, also of a key the model lacks (``stale_key_files``); it deletes the state file (B149)."""
    (target / 'profile_Main').rmdir()
    (target / folder).mkdir()
    make_symlink(target / folder / name, outside)
    make_symlink(target / folder / 'keynotes.txt', outside)
    gui = GuiStub()
    _run(tmp_path, gui, target, protected=(folder,)).save_click()
    _assert_refused(tmp_path, gui, save_flow.linked_profiles_text((), 'folder', (f'{folder}/{name}',)))


def test_linked_files_save_never_touches_do_not_block(tmp_path: Path, outside: Path, target: Path) -> None:
    links = [
        'notes.txt',
        'profile_notes.txt',
        'keymaps/key1.txt',
        'profile_Main/notes.txt',
        'profile_Main/keynotes.txt',
        'profile_Main/sub/key1.txt',
        'profile_Unlisted/key1.txt',
    ]
    for name in links:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        make_symlink(target / name, outside)
    gui = YesGui()
    protected = ('profile_notes.txt', 'profile_Main/keynotes.txt', 'profile_Unlisted')
    _run(tmp_path, gui, target, protected).save_click()
    assert gui.errors == []
    assert gui.events[-1] == 'Done!'
    assert [name for name in links if not (target / name).is_symlink()] == []
    assert outside.read_bytes() == OUTSIDE_TEXT


def test_unreadable_header_that_the_model_does_not_write_may_be_a_link(
    tmp_path: Path, outside: Path, target: Path
) -> None:
    make_symlink(target / 'user_header.txt', outside)
    gui = YesGui()
    run = _run(tmp_path, gui, target, protected=('user_header.txt',))
    run.state.settings.user_header_line_list = []
    run.save_click()
    assert gui.errors == []
    assert (target / 'user_header.txt').is_symlink()


def test_the_target_folder_itself_may_be_a_link(tmp_path: Path, target: Path) -> None:
    alias = tmp_path / 'alias'
    make_symlink(alias, target)
    gui = GuiStub()
    _run(tmp_path, gui, alias).save_click()
    assert gui.errors == []
    assert (target / 'profile_Main' / 'key1.txt').is_file()


def test_folder_that_cannot_be_checked_refuses(tmp_path: Path, target: Path) -> None:
    def refuse(root: str, scope: SaveScope) -> tuple[str, ...]:
        del scope
        raise PermissionError(13, 'Access is denied', root)

    gui = GuiStub()
    _run(tmp_path, gui, target).with_deps(linked_files=refuse).save_click()
    assert len(gui.errors) == 1
    assert 'Access is denied' in gui.errors[0]
    assert gui.events == ['Save cancelled']
    assert not (tmp_path / 'backups').exists()


def test_linked_files_of_no_folder(tmp_path: Path) -> None:
    scope = SaveScope(folders=frozenset(), files=frozenset(), protected=frozenset())
    assert link_check.linked_files(str(tmp_path / 'gone'), scope) == ()
    assert link_check.linked_files('', scope) == ()


@pytest.mark.parametrize('linked', ['profile_Straße/notes.txt', 'profile_Straße/sub/deep.txt'])
def test_unicode_casefold_sibling_folder_still_refuses_links(tmp_path: Path, outside: Path, linked: str) -> None:
    """``profile_Straße`` is not paired with ``profile_Strasse`` by sync_plan, so Save would RMDIR it."""
    root = tmp_path / 'unicode_target'
    (root / 'profile_Strasse').mkdir(parents=True)
    link = root / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    make_symlink(link, outside)
    before = sorted(root.rglob('*'))

    device = DuckyPadDevice()
    device.device_type = device.dp24
    device.connection_type = device.local_dir
    profile = dp_profile()
    profile.name = 'Strasse'
    add_blank_key(profile, 0)
    state = make_session(device=device, profiles=[profile], root_path=str(root))
    gui = GuiStub()
    make_save_run(tmp_path, gui, state, apply_sync=file_sync.apply_sync).save_click()
    _assert_refused(tmp_path, gui, save_flow.linked_profiles_text((), 'folder', (linked,)))
    assert outside.read_bytes() == OUTSIDE_TEXT
    assert sorted(root.rglob('*')) == before


def test_uppercase_state_file_link_refuses(tmp_path: Path, outside: Path, target: Path) -> None:
    make_symlink(target / 'profile_Main' / 'STATE_DPP.SPS', outside)
    gui = GuiStub()
    _run(tmp_path, gui, target).save_click()
    _assert_refused(tmp_path, gui, save_flow.linked_profiles_text((), 'folder', ('profile_Main/STATE_DPP.SPS',)))
    assert outside.read_bytes() == OUTSIDE_TEXT


def _sync_touched_files(device_root: Path, ops: Sequence[DpFileOp]) -> set[str]:
    touched: set[str] = set()
    for op in ops:
        rel = op_rel_path(op)
        if op.action in {FileAction.COPY_FILE, FileAction.DELETE_FILE}:
            touched.add(rel)
        elif op.action == FileAction.RMDIR:
            folder = device_root / rel
            if folder.is_dir():
                for child in folder.rglob('*'):
                    if child.is_file():
                        touched.add(child.relative_to(device_root).as_posix())
    return touched


def test_save_scope_covers_every_file_sync_plan_writes_or_deletes(tmp_path: Path) -> None:
    device = tmp_path / 'device'
    model = tmp_path / 'model'
    device_files = (
        'profile_info.txt',
        'notes.txt',
        'keymaps/key1.txt',
        'profile_Strasse/config.txt',
        'profile_Strasse/key1.txt',
        'profile_Strasse/key9.txt',
        'profile_Strasse/notes.txt',
        'profile_Strasse/sub/deep.txt',
        'profile_Strasse/state_dpp.sps',
        'profile_desk/config.txt',
        'profile_desk/key1.txt',
        'profile_desk/notes.txt',
        'profile_desk/sub/deep.txt',
        'profile_Straße/config.txt',
        'profile_Straße/notes.txt',
        'profile_Straße/sub/deep.txt',
        'profile_Removed/notes.txt',
        'profile_Removed/sub/keep.txt',
        'profile_Removed/sub/drop.txt',
        'profile_Unlisted/key1.txt',
    )
    for rel in device_files:
        path = device / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('old\n', encoding='utf-8')
    for rel in (
        'profile_info.txt',
        'profile_Strasse/config.txt',
        'profile_Strasse/key1.txt',
        'profile_DESK/config.txt',
        'profile_DESK/key1.txt',
    ):
        path = model / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('new\n', encoding='utf-8')

    protected = frozenset({'profile_Removed/sub/keep.txt', 'profile_Unlisted'})
    profiles = []
    for name in ('Strasse', 'DESK'):
        profile = dp_profile()
        profile.name = name
        add_blank_key(profile, 0)
        profiles.append(profile)
    scope = make_save_scope(profiles, dp_global_settings(), DuckyPadDevice().dp24, protected)
    ops = sync_scan.get_file_sync_ops(str(device), str(model), protected)

    for rel in sorted(_sync_touched_files(device, ops)):
        assert scope.may_touch(rel), f'may_touch missed sync target: {rel}'
        parts = rel.split('/')
        for depth in range(1, len(parts)):
            ancestor = '/'.join(parts[:depth])
            assert scope.may_enter(ancestor), f'may_enter missed ancestor {ancestor} of {rel}'

    untouched = (
        'notes.txt',
        'keymaps/key1.txt',
        'profile_Strasse/notes.txt',
        'profile_Strasse/sub/deep.txt',
        'profile_desk/notes.txt',
        'profile_desk/sub/deep.txt',
        'profile_Removed/sub/keep.txt',
        'profile_Unlisted/key1.txt',
    )
    for rel in untouched:
        assert not scope.may_touch(rel), f'may_touch unexpectedly true for untouched: {rel}'
