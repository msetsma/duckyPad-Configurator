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


def _write_2020_profile(root: Path, name: str = 'Desk') -> None:
    folder = root / f'profile_{name}'
    folder.mkdir(parents=True, exist_ok=True)
    config_lines = [f'z{i} K{i}\n' for i in range(1, 16)]
    text_io.write_text(folder / 'config.txt', ''.join(config_lines))
    for i in range(1, 16):
        text_io.write_text(folder / f'key{i}.txt', f'DELAY {i * 10}\n')
    text_io.write_text(root / 'profile_info.txt', f'1 {name}\n')


def _write_pro_profile(root: Path, name: str = 'Desk') -> None:
    folder = root / f'profile_{name}'
    folder.mkdir(parents=True, exist_ok=True)
    pro_numbers = [DP20_TO_DP24_LOOKUP_0IDX[i] + 1 for i in range(15)]
    config_lines = [f'z{num} K{idx}\n' for idx, num in enumerate(pro_numbers, 1)]
    text_io.write_text(folder / 'config.txt', ''.join(config_lines))
    for idx, num in enumerate(pro_numbers, 1):
        text_io.write_text(folder / f'key{num}.txt', f'DELAY {idx * 10}\n')
    text_io.write_text(root / 'profile_info.txt', f'1 {name}\n')


def _slot_map(state: dict[str, object]) -> dict[int, str]:
    profile = state['profile']
    assert isinstance(profile, dict)
    return {key['slot']: key['name'] for key in profile['keys']}


_EXPECTED_PRO_SLOTS = {DP20_TO_DP24_LOOKUP_0IDX[i]: f'K{i + 1}' for i in range(15)}


def test_sync_asks_layout_again_after_2020_folder_becomes_pro(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    remote, clone_a, clone_b = _clone_pair(tmp_path)
    _write_2020_profile(clone_a)
    _git(clone_a, 'config', 'user.name', 'Test')
    _git(clone_a, 'config', 'user.email', 'test@example.invalid')
    _git(clone_a, 'add', '.')
    _git(clone_a, 'commit', '-m', 'dp20 base')
    _git(clone_a, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(clone_b))

    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        # PC A opens as "made from 2020, use on Pro", saves (converts to Pro on disk), commits and pushes.
        opened_a = _command(peer_a, 'open_folder', [False, True], path=str(clone_a))
        assert _slot_map(opened_a) == _EXPECTED_PRO_SLOTS
        _command(peer_a, 'save', [True])
        _command(peer_a, 'git_commit', message='convert to pro')
        _command(peer_a, 'git_push')

        # PC B opens its older 2020 clone with the same answers, then Syncs.
        opened_b = _command(peer_b, 'open_folder', [False, True], path=str(clone_b))
        assert _slot_map(opened_b) == _EXPECTED_PRO_SLOTS
        synced = _command(peer_b, 'git_sync', [True])
        assert len(synced['questions']) == 1
        assert synced['questions'][0]['kind'] == 'askyesno'
        assert 'made from' in synced['questions'][0]['message']
        assert _slot_map(synced) == _EXPECTED_PRO_SLOTS
        assert synced['device_model'] == 'pro'
        assert synced['editable'] is True
        # Saving after Sync must not scramble or rewrite any source files (only compiles missing .dsb).
        saved = _command(peer_b, 'save', [True])
        assert saved['questions'][0]['kind'] == 'save_preview'
        assert _git(clone_b, 'diff', '--name-only') == ''


def test_pull_asks_layout_again_after_pro_folder_becomes_2020(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    remote, clone_a, clone_b = _clone_pair(tmp_path)
    _write_pro_profile(clone_a)
    _git(clone_a, 'config', 'user.name', 'Test')
    _git(clone_a, 'config', 'user.email', 'test@example.invalid')
    _git(clone_a, 'add', '.')
    _git(clone_a, 'commit', '-m', 'pro base')
    _git(clone_a, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(clone_b))

    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        # PC A opens as "made from Pro, use on 2020", saves (converts to 2020 on disk), commits and pushes.
        opened_a = _command(peer_a, 'open_folder', [True, False], path=str(clone_a))
        assert _slot_map(opened_a) == _EXPECTED_PRO_SLOTS
        _command(peer_a, 'save', [True])
        _command(peer_a, 'git_commit', message='convert to 2020')
        _command(peer_a, 'git_push')

        # PC B opens its older Pro clone as "made from Pro, use on Pro", then Pulls.
        opened_b = _command(peer_b, 'open_folder', [True, True], path=str(clone_b))
        assert _slot_map(opened_b) == _EXPECTED_PRO_SLOTS
        pulled = _command(peer_b, 'git_pull', [False])
        assert len(pulled['questions']) == 1
        assert pulled['questions'][0]['kind'] == 'askyesno'
        assert 'made from' in pulled['questions'][0]['message']
        assert _slot_map(pulled) == _EXPECTED_PRO_SLOTS
        assert pulled['device_model'] == 'pro'
        assert pulled['editable'] is True


def test_cancelling_layout_question_after_merge_disables_editing_and_save(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    remote, clone_a, clone_b = _clone_pair(tmp_path)
    _write_2020_profile(clone_a)
    _git(clone_a, 'config', 'user.name', 'Test')
    _git(clone_a, 'config', 'user.email', 'test@example.invalid')
    _git(clone_a, 'add', '.')
    _git(clone_a, 'commit', '-m', 'dp20 base')
    _git(clone_a, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(clone_b))

    with open_peer_ctx(monkeypatch) as peer_a, open_peer_ctx(monkeypatch) as peer_b:
        _command(peer_a, 'open_folder', [False, True], path=str(clone_a))
        _command(peer_a, 'save', [True])
        _command(peer_a, 'git_commit', message='convert to pro')
        _command(peer_a, 'git_push')

        _command(peer_b, 'open_folder', [False, True], path=str(clone_b))
        # Cancel layout question (None), then dismiss the error dialog (None).
        cancelled = _command(peer_b, 'git_pull', [None, None])
        assert cancelled['questions'][0]['kind'] == 'askyesno'
        assert cancelled['questions'][1]['kind'] == 'showerror'
        assert cancelled['editable'] is False
        assert cancelled['target_unknown'] is True
        refused_save = _command(peer_b, 'save', [None])
        assert refused_save['questions'][0]['kind'] == 'showerror'


def test_connect_fallback_folder_asks_layout_after_pull(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    remote, clone_a, clone_b = _clone_pair(tmp_path)
    _write_2020_profile(clone_a)
    _git(clone_a, 'add', '.')
    _git(clone_a, 'commit', '-m', 'dp20 base')
    _git(clone_a, 'push', '-u', 'origin', 'main')
    _git(tmp_path, 'clone', str(remote), str(clone_b))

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
        pulled = _command(client, 'git_pull', [True])
        assert pulled['questions'][0]['kind'] == 'askyesno'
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


def test_pull_enabling_previously_unlisted_profile_asks_layout(peer: Peer, tmp_path: Path) -> None:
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
    pulled = _command(peer, 'git_pull', [True])
    assert len(pulled['questions']) == 1
    assert pulled['questions'][0]['kind'] == 'askyesno'
    assert pulled['profile_names'] == ['Desk', 'Hidden']


@contextmanager
def open_peer_ctx(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    yield from open_peer(monkeypatch)
