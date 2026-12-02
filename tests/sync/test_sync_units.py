"""Characterization: the small pieces of the sync: filter, md5 diff, state_dpp.sps ops, DpFileOp."""

from pathlib import Path

import pytest

from dpconfig.adapters import sync_scan
from dpconfig.domain import sync_plan
from dpconfig.domain.file_op import DpFileOp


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
    op = DpFileOp()
    op.action = action
    op.source_parent = parent
    op.source_path = path
    op.local_dir = local_dir
    if destination_parent is not None:
        op.destination_parent = destination_parent
        op.destination_path = path
    return op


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
        ('rmf', 'profileX', '/dev/profileX', 'state_dpp.sps', None, None),
        ('rmf', 'profile_A', '/dev/profile_A', 'state_dpp.sps', None, None),
        ('rmf', 'profile_N', '/dev/profile_N', 'state_dpp.sps', None, None),
    ]


def test_dp_file_op_defaults_and_action_names() -> None:
    op = DpFileOp()
    assert (op.mkdir, op.rmdir, op.copy_file, op.delete_file) == ('mkdir', 'rmdir', 'cpf', 'rmf')
    fields = (op.action, op.source_parent, op.source_path, op.destination_parent, op.destination_path, op.local_dir)
    assert fields == (None,) * 6
    assert str(op).startswith('dp_file_op(')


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
    op = _op('cpf', 'SRC', 'key1.txt', 'profile_A')
    op.destination_parent = 'DST'
    op.destination_path = 'key1.txt'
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
