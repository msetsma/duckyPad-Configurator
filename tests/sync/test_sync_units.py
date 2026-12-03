"""Characterization: the small pieces of the sync: filter, md5 diff, state_dpp.sps ops, DpFileOp."""

import dataclasses
from pathlib import Path

import pytest

from dpconfig.adapters import sync_exec, sync_scan
from dpconfig.domain import sync_plan
from dpconfig.domain.file_op import DpFileOp, FileAction
from sync.abort_cases import read_tree, write_tree


FILTER_TABLE = [
    ('profile_Alpha', True),
    ('PROFILE_Upper', True),
    ('profile1_legacy', False),
    ('profile', False),
    ('dpkm_German.txt', True),
    ('config.txt', True),
    ('Config.TXT', True),
    ('key1.txt', True),
    ('key12-release.dsb', True),
    ('keyboard_notes.txt', True),
    ('KEY7.TXT', True),
    ('profile_info.txt', True),
    ('user_header.txt', True),
    ('  key1.txt  ', True),
    ('keymaps', False),
    ('my_keymaps_dpkm_x.txt', False),
    ('profile_KEYMAPS', False),
    ('state.sps', False),
    ('state_dpp.sps', False),
    ('dp_settings.txt', False),
    ('README.md', False),
    ('notes.md', False),
    ('', False),
]


@pytest.mark.parametrize(('name', 'expected'), FILTER_TABLE)
def test_is_duckypad_file(name: str, expected: bool) -> None:
    assert sync_plan.is_duckypad_file(name) is expected


def test_whitelist_and_blacklist_contents() -> None:
    assert sync_plan.DUCKYPAD_FILE_WHITELIST == (
        'profile_',
        'dpkm_',
        'config.txt',
        'key',
        'profile_info.txt',
        'user_header.txt',
    )
    assert sync_plan.DUCKYPAD_FILE_BLACKLIST == ('keymaps',)


@pytest.mark.parametrize(
    ('left', 'right', 'expected'),
    [
        (b'abc', b'abc', False),
        (b'abc', b'abd', True),
        (b'abc\n', b'abc\r\n', True),
        (b'', b'', False),
        (b'', b'\x00', True),
    ],
)
def test_is_file_different(left: bytes, right: bytes, expected: bool, tmp_path: Path) -> None:
    (tmp_path / 'a').write_bytes(left)
    (tmp_path / 'b').write_bytes(right)
    assert sync_scan.is_file_different(tmp_path / 'a', tmp_path / 'b') is expected


def _op(action: str, parent: str, path: str, local_dir: str = '', destination_parent: str | None = None) -> DpFileOp:
    return DpFileOp(
        action=action,
        local_dir=local_dir,
        source_parent=parent,
        source_path=path,
        destination_parent=destination_parent,
        destination_path=None if destination_parent is None else path,
    )


def _sps_view(ops: list[DpFileOp]) -> list[tuple[object, ...]]:
    return sorted(
        (o.action, o.local_dir, o.source_parent, o.source_path, o.destination_parent, o.destination_path) for o in ops
    )


def test_get_remove_sps_ops_selects_profile_parents_and_dedups() -> None:
    ops = [
        _op('rmf', '/dev/profile_A', 'key1.txt', 'profile_A'),
        _op('cpf', '/bak/profile_A', 'key3.txt', 'profile_A', destination_parent='/dev/profile_A'),
        _op('cpf', '/bak/profile_N', 'key1.txt', 'profile_N', destination_parent='/dev/profile_N'),
        _op('cpf', '/bak', 'profile_G/key1.txt', '', destination_parent='/dev'),
        _op('mkdir', '/dev', 'profile_B'),
        _op('rmf', '/dev/profileX', 'key1.txt', 'profileX'),
        _op('rmf', '/dev/Profile_C', 'key1.txt', 'Profile_C'),
        _op('rmf', '/dev/notes', 'key1.txt', 'notes'),
    ]
    result = sync_plan.get_remove_sps_ops(ops)
    assert _sps_view(result) == [
        ('rmf', 'Profile_C', '/dev/Profile_C', 'state_dpp.sps', None, None),  # B149: any case, as the load
        ('rmf', 'profileX', '/dev/profileX', 'state_dpp.sps', None, None),
        ('rmf', 'profile_A', '/dev/profile_A', 'state_dpp.sps', None, None),
        ('rmf', 'profile_N', '/dev/profile_N', 'state_dpp.sps', None, None),
    ]


@pytest.mark.parametrize('root', ['Profiles', 'profiles_backup', 'profile_A'])
def test_state_file_of_a_root_named_like_a_profile_stays(tmp_path: Path, root: str) -> None:
    """B149: a user-picked folder may be named 'Profiles'; its top level is no profile folder."""
    device, backup = tmp_path / root, tmp_path / 'backup'
    write_tree(device, {'profile_info.txt': b'1 A', 'state_dpp.sps': b'mine', 'profile_A/state_dpp.sps': b'old'})
    write_tree(backup, {'profile_info.txt': b'1 A\n2 B', 'profile_A/key1.txt': b'a', 'profile_B/key1.txt': b'b'})
    sync_exec.apply_ops_msc(sync_scan.get_file_sync_ops(str(device), str(backup)))
    assert read_tree(device) == {**read_tree(backup), 'state_dpp.sps': b'mine'}


def test_action_names() -> None:
    """B79: the names are constants, not attributes of an op."""
    assert [str(action) for action in FileAction] == ['mkdir', 'rmdir', 'cpf', 'rmf', 'mvdir']


def test_dp_file_op_is_frozen_and_has_no_empty_source() -> None:
    """B80: a planned op cannot change, and an op without its source cannot exist."""
    op = _op(FileAction.MKDIR, '/dev', 'profile_B')
    with pytest.raises(dataclasses.FrozenInstanceError):
        vars(DpFileOp)['__setattr__'](op, 'action', 'rmdir')
    required = {field.name for field in dataclasses.fields(DpFileOp) if field.default is dataclasses.MISSING}
    assert required == {'action', 'local_dir', 'source_parent', 'source_path'}


def test_device_side_is_the_destination_of_a_copy() -> None:
    copy = DpFileOp(
        action=FileAction.COPY_FILE,
        local_dir='',
        source_parent='/bak',
        source_path='a',
        destination_parent='/dev',
        destination_path='b',
    )
    delete = _op(FileAction.DELETE_FILE, '/dev', 'c')
    assert (copy.device_parent, copy.device_path) == ('/dev', 'b')
    assert (delete.device_parent, delete.device_path) == ('/dev', 'c')


def test_op_without_a_destination_says_none() -> None:
    assert str(_op('rmf', '/dev', 'c')).endswith('  destination_parent=None,\n  destination_path=None\n)')


def test_dp_file_op_equality_and_hash() -> None:
    first = _op('rmf', '/dev/profile_A', 'key1.txt', 'profile_A')
    same = _op('rmf', '/dev/profile_A', 'key1.txt', 'profile_A')
    other = _op('rmf', '/dev/profile_A', 'key1.txt', 'profile_B')
    assert first == same
    assert hash(first) == hash(same)
    assert first != other
    assert len({first, same, other}) == 2
    assert first.__eq__('not an op') is NotImplemented


def test_dp_file_op_str() -> None:
    op = _op('cpf', 'SRC', 'key1.txt', 'profile_A', destination_parent='DST')
    assert str(op) == (
        'dp_file_op(\n'
        '  action=cpf,\n'
        '  local_dir=profile_A,\n'
        '  source_parent=SRC,\n'
        '  source_path=key1.txt,\n'
        '  destination_parent=DST,\n'
        '  destination_path=key1.txt\n'
        ')'
    )


def test_empty_root_raises_like_os_listdir(tmp_path: Path) -> None:
    """os.listdir('') raised FileNotFoundError; the plan must not list the working directory."""
    with pytest.raises(FileNotFoundError):
        sync_scan.get_file_sync_ops('', str(tmp_path))
