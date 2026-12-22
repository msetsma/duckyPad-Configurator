import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import ds_stdlib, text_io
from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX
from dpconfig.entrypoints.core_process.core import Core, build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from services.test_git_flow import _clone_pair, _command, _git, open_peer


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    yield from open_peer(monkeypatch)


def _write_2020_profile(root: Path, name: str = 'Desk', *, named: bool = True) -> None:
    folder = root / f'profile_{name}'
    folder.mkdir(parents=True, exist_ok=True)
    config_lines = [f'z{i} K{i}\n' if named else f'z{i} \n' for i in range(1, 16)]
    text_io.write_text(folder / 'config.txt', ''.join(config_lines))
    for i in range(1, 16):
        text_io.write_text(folder / f'key{i}.txt', f'DELAY {i * 10}\n')
    text_io.write_text(root / 'profile_info.txt', f'1 {name}\n')


def _write_pro_profile(root: Path, name: str = 'Desk', *, named: bool = True) -> None:
    folder = root / f'profile_{name}'
    folder.mkdir(parents=True, exist_ok=True)
    pro_numbers = [DP20_TO_DP24_LOOKUP_0IDX[i] + 1 for i in range(15)]
    config_lines = [f'z{num} K{idx}\n' if named else f'z{num} \n' for idx, num in enumerate(pro_numbers, 1)]
    text_io.write_text(folder / 'config.txt', ''.join(config_lines))
    for idx, num in enumerate(pro_numbers, 1):
        text_io.write_text(folder / f'key{num}.txt', f'DELAY {idx * 10}\n')
    text_io.write_text(root / 'profile_info.txt', f'1 {name}\n')


def _slot_map(state: dict[str, object]) -> dict[int, str]:
    profile = state['profile']
    assert isinstance(profile, dict)
    return {key['slot']: key['name'] for key in profile['keys']}


def _init_pair(tmp_path: Path, writer: object, *, autocrlf: str = 'false') -> tuple[Path, Path, Path]:
    remote, clone_a, clone_b = _clone_pair(tmp_path)
    _git(clone_a, 'config', 'core.autocrlf', autocrlf)
    _git(clone_a, 'config', 'user.name', 'Test')
    _git(clone_a, 'config', 'user.email', 'test@example.invalid')
    assert callable(writer)
    writer(clone_a)
    _git(clone_a, 'add', '.')
    _git(clone_a, 'commit', '-m', 'base')
    _git(clone_a, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', '-c', f'core.autocrlf={autocrlf}', str(remote), str(clone_b))
    _git(clone_b, 'config', 'core.autocrlf', autocrlf)
    return remote, clone_a, clone_b


_EXPECTED_PRO_SLOTS = {DP20_TO_DP24_LOOKUP_0IDX[i]: f'K{i + 1}' for i in range(15)}


@pytest.mark.parametrize('autocrlf', ['false', 'true'])
@pytest.mark.parametrize('is_pro', [True, False])
def test_everyday_syncs_editing_key7_never_ask_layout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, is_pro: bool, autocrlf: str
) -> None:
    writer = _write_pro_profile if is_pro else _write_2020_profile
    _, clone_a, clone_b = _init_pair(tmp_path, writer, autocrlf=autocrlf)

    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        opened_a = _command(peer_a, 'open_folder', [is_pro, is_pro], path=str(clone_a))
        opened_b = _command(peer_b, 'open_folder', [is_pro, is_pro], path=str(clone_b))
        assert _slot_map(opened_a) == _EXPECTED_PRO_SLOTS
        assert _slot_map(opened_b) == _EXPECTED_PRO_SLOTS

        key7_slot = 6 if is_pro else DP20_TO_DP24_LOOKUP_0IDX[6]
        for round_num in range(1, 3):
            _command(peer_a, 'select_key', slot=key7_slot)
            _command(peer_a, 'store_script', profile=0, slot=key7_slot, tab='press', text=f'DELAY {700 + round_num}\n')
            _command(peer_a, 'save', [True])
            _command(peer_a, 'git_commit', message=f'edit key7 round {round_num}')
            _command(peer_a, 'git_push')

            synced_b = _command(peer_b, 'git_sync')
            assert synced_b['questions'] == []
            assert _slot_map(synced_b) == _EXPECTED_PRO_SLOTS
            assert synced_b['editable'] is True

            _command(peer_b, 'select_key', slot=key7_slot)
            _command(peer_b, 'store_script', profile=0, slot=key7_slot, tab='press', text=f'DELAY {800 + round_num}\n')
            _command(peer_b, 'save', [True])
            _command(peer_b, 'git_commit', message=f'reply key7 round {round_num}')
            _command(peer_b, 'git_push')

            synced_a = _command(peer_a, 'git_sync')
            assert synced_a['questions'] == []
            assert _slot_map(synced_a) == _EXPECTED_PRO_SLOTS


@pytest.mark.parametrize('target_is_pro', [True, False])
def test_sync_switches_silently_after_2020_folder_becomes_pro(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, target_is_pro: bool
) -> None:
    _, clone_a, clone_b = _init_pair(tmp_path, _write_2020_profile)

    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        opened_a = _command(peer_a, 'open_folder', [False, True], path=str(clone_a))
        assert _slot_map(opened_a) == _EXPECTED_PRO_SLOTS
        _command(peer_a, 'save', [True])
        _command(peer_a, 'git_commit', message='convert to pro')
        _command(peer_a, 'git_push')

        opened_b = _command(peer_b, 'open_folder', [False, target_is_pro], path=str(clone_b))
        assert _slot_map(opened_b) == _EXPECTED_PRO_SLOTS
        synced = _command(peer_b, 'git_sync')
        assert synced['questions'] == []
        assert _slot_map(synced) == _EXPECTED_PRO_SLOTS
        assert synced['device_model'] == ('pro' if target_is_pro else 'dp20')
        assert synced['editable'] is True
        if target_is_pro:
            saved = _command(peer_b, 'save', [True])
            assert saved['questions'][0]['kind'] == 'save_preview'
            assert _git(clone_b, 'diff', '--name-only') == ''


@pytest.mark.parametrize('target_is_pro', [True, False])
def test_pull_switches_silently_after_pro_folder_becomes_2020(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, target_is_pro: bool
) -> None:
    _, clone_a, clone_b = _init_pair(tmp_path, _write_pro_profile)

    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        opened_a = _command(peer_a, 'open_folder', [True, False], path=str(clone_a))
        assert _slot_map(opened_a) == _EXPECTED_PRO_SLOTS
        _command(peer_a, 'save', [True])
        _command(peer_a, 'git_commit', message='convert to 2020')
        _command(peer_a, 'git_push')

        opened_b = _command(peer_b, 'open_folder', [True, target_is_pro], path=str(clone_b))
        assert _slot_map(opened_b) == _EXPECTED_PRO_SLOTS
        pulled = _command(peer_b, 'git_pull')
        assert pulled['questions'] == []
        assert _slot_map(pulled) == _EXPECTED_PRO_SLOTS
        assert pulled['device_model'] == ('pro' if target_is_pro else 'dp20')
        assert pulled['editable'] is True


def test_convert_and_edit_at_once_switches_silently_both_directions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, clone_a, clone_b = _init_pair(tmp_path, _write_2020_profile)

    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        _command(peer_a, 'open_folder', [False, True], path=str(clone_a))
        _command(peer_a, 'select_key', slot=6)
        _command(peer_a, 'store_script', profile=0, slot=6, tab='press', text='DELAY 999\n')
        _command(peer_a, 'rename_key', profile=0, slot=6, text='Edited6')
        _command(peer_a, 'save', [True])
        _command(peer_a, 'git_commit', message='convert to pro and edit')
        _command(peer_a, 'git_push')

        _command(peer_b, 'open_folder', [False, True], path=str(clone_b))
        pulled = _command(peer_b, 'git_pull')
        assert pulled['questions'] == []
        assert _slot_map(pulled)[6] == 'Edited6'
        assert _slot_map(pulled)[18] == 'K15'


def test_unnamed_keys_and_duplicate_scripts_and_unsaved_edits(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _, clone_a, clone_b = _init_pair(tmp_path, lambda root: _write_2020_profile(root, named=False))

    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        _command(peer_a, 'open_folder', [False, True], path=str(clone_a))
        _command(peer_a, 'save', [True])
        _command(peer_a, 'git_commit', message='convert unnamed keys to pro')
        _command(peer_a, 'git_push')

        _command(peer_b, 'open_folder', [False, True], path=str(clone_b))
        # Add unsaved edits in memory before pulling; layout check must use git old HEAD, not the edited model.
        _command(peer_b, 'select_key', slot=0)
        _command(peer_b, 'store_script', profile=0, slot=0, tab='press', text='DELAY 12345\n')
        _command(peer_b, 'rename_key', profile=0, slot=0, text='Unsaved')
        # Confirm "Pull without saving" (True); no layout question should follow.
        pulled = _command(peer_b, 'git_pull', [True])
        assert len(pulled['questions']) == 1
        assert pulled['questions'][0]['title'] == 'Unsaved changes'
        assert pulled['editable'] is True
        assert sorted(_slot_map(pulled)) == sorted(_EXPECTED_PRO_SLOTS)


def test_duplicate_scripts_ambiguous_tie_asks_choice_with_cancel_and_clear_text(peer: Peer, tmp_path: Path) -> None:
    def write_dup_2020(root: Path) -> None:
        folder = root / 'profile_Desk'
        folder.mkdir(parents=True)
        text_io.write_text(folder / 'config.txt', 'z4 \nz5 \nz6 \nz7 \n')
        for n in (4, 5, 6, 7):
            text_io.write_text(folder / f'key{n}.txt', 'DELAY 10\n')
        text_io.write_text(root / 'profile_info.txt', '1 Desk\n')

    _, clone_a, clone_b = _init_pair(tmp_path, write_dup_2020)
    # Delete key4: {4,5,6,7} -> {5,6,7} with identical scripts is a genuine tie between 2020 delete and Pro convert+delete.
    text_io.write_text(clone_a / 'profile_Desk/config.txt', 'z5 \nz6 \nz7 \n')
    (clone_a / 'profile_Desk/key4.txt').unlink()
    _git(clone_a, 'add', '-A')
    _git(clone_a, 'commit', '-m', 'drop one identical key')
    _git(clone_a, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [False, True], path=str(clone_b))
    # Answer 1 (Load as 2020 layout) -> right answer keeps slots 5, 6, 8 (Pro 0-indexed for 2020 keys 5, 6, 7).
    pulled = _command(peer, 'git_pull', [1])
    assert len(pulled['questions']) == 1
    q = pulled['questions'][0]
    assert q['kind'] == 'askchoice'
    assert q['choices'] == ['Load as Pro layout', 'Load as 2020 layout']
    assert 'pull' in q['message'].lower()
    assert '2020' in q['message'] and 'Pro' in q['message']
    assert sorted(_slot_map(pulled)) == [5, 6, 8]


def test_wrong_answer_on_ambiguous_prompt_vs_cancel(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def write_only_1_to_3(root: Path) -> None:
        folder = root / 'profile_Desk'
        folder.mkdir(parents=True)
        text_io.write_text(folder / 'config.txt', 'z1 K1\nz2 K2\nz3 K3\n')
        for n in (1, 2, 3):
            text_io.write_text(folder / f'key{n}.txt', f'DELAY {n * 10}\n')
        text_io.write_text(root / 'profile_info.txt', '1 Desk\n')

    _, clone_a, clone_b = _init_pair(tmp_path, write_only_1_to_3)
    # Brand-new keys 4..7 added on 2020 (all <= 15): impossible to tell from before (only 1..3) whether Pro or 2020.
    text_io.write_text(clone_a / 'profile_Desk/config.txt', 'z1 K1\nz2 K2\nz3 K3\nz4 K4\nz5 K5\nz6 K6\nz7 K7\n')
    for n in (4, 5, 6, 7):
        text_io.write_text(clone_a / f'profile_Desk/key{n}.txt', f'DELAY {n * 10}\n')
    _git(clone_a, 'add', '-A')
    _git(clone_a, 'commit', '-m', 'add keys 4 to 7')
    _git(clone_a, 'push', 'origin', 'main')

    clone_c = tmp_path / 'clone_c'
    _git(tmp_path, 'clone', str(clone_b), str(clone_c))
    _git(clone_c, 'remote', 'set-url', 'origin', _git(clone_b, 'remote', 'get-url', 'origin'))

    with open_peer_ctx(monkeypatch) as peer_cancel, open_peer_ctx(monkeypatch) as peer_wrong:
        _command(peer_cancel, 'open_folder', [False, True], path=str(clone_b))
        # Cancel (-1) disables editing and Save so wrong default cannot scramble keys.
        cancelled = _command(peer_cancel, 'git_pull', [-1, None])
        assert cancelled['questions'][0]['kind'] == 'askchoice'
        assert cancelled['questions'][1]['kind'] == 'showerror'
        assert cancelled['editable'] is False
        assert cancelled['target_unknown'] is True
        refused = _command(peer_cancel, 'save', [None])
        assert refused['questions'][0]['kind'] == 'showerror'

        # Choosing 0 (Pro) when the files are 2020 loads keys at Pro slots 3..6 instead of 4,5,6,8.
        _command(peer_wrong, 'open_folder', [False, True], path=str(clone_c))
        wrong = _command(peer_wrong, 'git_pull', [0])
        assert wrong['questions'][0]['kind'] == 'askchoice'
        assert _slot_map(wrong)[3] == 'K4'


def test_only_keys_1_to_3_and_encoders_and_expansion_modules(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def write_1_to_3(root: Path) -> None:
        folder = root / 'profile_Desk'
        folder.mkdir(parents=True)
        text_io.write_text(folder / 'config.txt', 'z1 K1\nz2 K2\nz3 K3\n')
        for n in (1, 2, 3):
            text_io.write_text(folder / f'key{n}.txt', f'DELAY {n * 10}\n')
        text_io.write_text(root / 'profile_info.txt', '1 Desk\n')

    _, clone_a, clone_b = _init_pair(tmp_path, write_1_to_3)
    with open_peer_ctx(monkeypatch) as peer_b:
        _command(peer_b, 'open_folder', [False, True], path=str(clone_b))
        # Edit only key2: stays silent.
        text_io.write_text(clone_a / 'profile_Desk/key2.txt', 'DELAY 222\n')
        _git(clone_a, 'add', '-A')
        _git(clone_a, 'commit', '-m', 'edit key2')
        _git(clone_a, 'push', 'origin', 'main')
        pulled_1 = _command(peer_b, 'git_pull')
        assert pulled_1['questions'] == []

        # Add rotary encoder (key21) and expansion module channel (key37): impossible on 2020 -> switches to Pro silently.
        text_io.write_text(clone_a / 'profile_Desk/config.txt', 'z1 K1\nz2 K2\nz3 K3\nz21 EncCW\nz37 Exp1\n')
        text_io.write_text(clone_a / 'profile_Desk/key21.txt', 'MK_VOLUP\n')
        text_io.write_text(clone_a / 'profile_Desk/key37.txt', 'DELAY 5\n')
        _git(clone_a, 'add', '-A')
        _git(clone_a, 'commit', '-m', 'add encoder and expansion')
        _git(clone_a, 'push', 'origin', 'main')
        pulled_2 = _command(peer_b, 'git_pull')
        assert pulled_2['questions'] == []
        slots = _slot_map(pulled_2)
        assert slots[20] == 'EncCW' and slots[36] == 'Exp1'


def test_added_renamed_deleted_and_one_converted_with_unchanged_small_profile(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def write_two(root: Path) -> None:
        _write_2020_profile(root, 'Desk')
        small = root / 'profile_Small'
        small.mkdir()
        text_io.write_text(small / 'config.txt', 'z1 S1\nz2 S2\n')
        text_io.write_text(small / 'key1.txt', 'DELAY 1\n')
        text_io.write_text(small / 'key2.txt', 'DELAY 2\n')
        text_io.write_text(root / 'profile_info.txt', '1 Desk\n2 Small\n')

    _, clone_a, clone_b = _init_pair(tmp_path, write_two)
    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        _command(peer_a, 'open_folder', [False, True], path=str(clone_a))
        # Rename Desk -> Work, add an Empty profile, and save as Pro (Small keeps only keys 1..2).
        _command(peer_a, 'rename_profile', new_name='Work')
        _command(peer_a, 'new_profile', new_name='Empty')
        _command(peer_a, 'save', [True, True])
        _command(peer_a, 'git_commit', message='rename, add empty, convert to pro')
        _command(peer_a, 'git_push')

        _command(peer_b, 'open_folder', [False, True], path=str(clone_b))
        # Pull deletes profile_Desk (renamed to Work) and confirms Delete profiles? (True); no layout prompt.
        pulled = _command(peer_b, 'git_pull', [True])
        assert len(pulled['questions']) == 1
        assert pulled['questions'][0]['title'] == 'Delete profiles?'
        assert pulled['profile_names'] == ['Work', 'Empty', 'Small']
        assert _slot_map(pulled) == _EXPECTED_PRO_SLOTS


def test_connect_fallback_folder_switches_silently_after_pull(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    _, clone_a, clone_b = _init_pair(tmp_path, _write_2020_profile)

    with open_peer_ctx(monkeypatch) as peer_a:
        _command(peer_a, 'open_folder', [False, True], path=str(clone_a))
        _command(peer_a, 'save', [True])
        _command(peer_a, 'git_commit', message='convert to pro')
        _command(peer_a, 'git_push')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        base = Adapters.real(AppConfig.from_env({}))
        adapters = replace(base, connect_deps=lambda ui: replace(base.connect_deps(ui), scan=list))
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        opened = _command(client, 'connect', [True, str(clone_b), False, True])
        assert _slot_map(opened) == _EXPECTED_PRO_SLOTS
        pulled = _command(client, 'git_pull')
        assert pulled['questions'] == []
        assert _slot_map(pulled) == _EXPECTED_PRO_SLOTS
    finally:
        client.close()


def test_pad_copy_pull_follows_updated_pad_json_model_without_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')

    remote = tmp_path / 'remote.git'
    _git(tmp_path, 'init', '--bare', '--initial-branch=main', str(remote))
    lib = tmp_path / 'library'
    store = PadCopyStore(lib)
    copy = store.create('2020', 'Desk', serial='ABC12345')
    _write_2020_profile(copy.folder)
    _git(copy.folder, 'init', '-b', 'main')
    _git(copy.folder, 'add', '.')
    _git(copy.folder, 'commit', '-m', 'dp20 pad copy')
    _git(copy.folder, 'remote', 'add', 'origin', str(remote))
    _git(copy.folder, 'push', '-u', 'origin', 'main')

    other = tmp_path / 'other_copy'
    _git(tmp_path, 'clone', str(remote), str(other))
    for path in (other / 'profile_Desk').iterdir():
        path.unlink()
    _write_pro_profile(other)
    pad_json = text_io.read_text(other / 'pad.json').replace('"2020"', '"pro"')
    text_io.write_text(other / 'pad.json', pad_json)
    _git(other, 'add', '-A')
    _git(other, 'commit', '-m', 'upgrade pad copy to pro')
    _git(other, 'push', 'origin', 'main')

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), library_root=lib)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        opened = _command(client, 'open_pad_copy', folder=copy.folder.name)
        assert opened['device_model'] == 'dp20'
        assert _slot_map(opened) == _EXPECTED_PRO_SLOTS
        client.core.app.session.pad = {'serial': 'ABC12345'}
        pulled = _command(client, 'git_pull')
        assert pulled['questions'] == []
        assert pulled['device_model'] == 'pro'
        assert _slot_map(pulled) == _EXPECTED_PRO_SLOTS
        assert client.core.app.session.pad is None
    finally:
        client.close()


def test_pull_enabling_previously_unlisted_profile_asks_layout_choice(peer: Peer, tmp_path: Path) -> None:
    remote, clone_a, clone_b = _clone_pair(tmp_path)
    _write_2020_profile(clone_a, 'Desk')
    _write_pro_profile(clone_a, 'Hidden')
    text_io.write_text(clone_a / 'profile_info.txt', '1 Desk\n')
    _git(clone_a, 'add', '.')
    _git(clone_a, 'commit', '-m', 'base with hidden pro profile')
    _git(clone_a, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(clone_b))

    text_io.write_text(clone_a / 'profile_info.txt', '1 Desk\n2 Hidden\n')
    _git(clone_a, 'add', 'profile_info.txt')
    _git(clone_a, 'commit', '-m', 'enable hidden')
    _git(clone_a, 'push', 'origin', 'main')

    _command(peer, 'open_folder', [False, True], path=str(clone_b))
    pulled = _command(peer, 'git_pull', [0])
    assert len(pulled['questions']) == 1
    assert pulled['questions'][0]['kind'] == 'askchoice'
    assert pulled['profile_names'] == ['Desk', 'Hidden']


@contextmanager
def open_peer_ctx(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    yield from open_peer(monkeypatch)
