"""Characterization: shared.py filesystem helpers used by sync, backup and import/export.

Covers delete_path, reset_directory, get_profile_dir, zip_directory and
unzip_to_own_directory, including the B39 fix (the zip-slip check is a real
path-containment test, so a sibling folder such as temp_dirX is rejected).
"""

import os
import zipfile
from pathlib import Path

import pytest

import shared
from sync.sync_helpers import TREES_DIR, assert_golden, snapshot_tree


MIB = 1024 * 1024
SAMPLE_TREE = TREES_DIR / 'state_sps' / 'backup'


def test_delete_path_file_dir_and_missing(tmp_path: Path) -> None:
    (tmp_path / 'd' / 'sub').mkdir(parents=True)
    (tmp_path / 'd' / 'sub' / 'f.txt').write_bytes(b'x')
    (tmp_path / 'f.txt').write_bytes(b'x')
    shared.delete_path(tmp_path / 'd')
    shared.delete_path(str(tmp_path / 'f.txt'))
    shared.delete_path(tmp_path / 'missing')  # silently does nothing
    assert list(tmp_path.iterdir()) == []


def test_reset_directory_wipes_existing(tmp_path: Path) -> None:
    target = tmp_path / 'out'
    (target / 'sub').mkdir(parents=True)
    (target / 'sub' / 'f.txt').write_bytes(b'x')
    shared.reset_directory(str(target))
    assert target.is_dir()
    assert list(target.iterdir()) == []


def test_reset_directory_creates_missing_parents(tmp_path: Path) -> None:
    target = tmp_path / 'a' / 'b'
    shared.reset_directory(str(target))
    assert target.is_dir()


def test_get_profile_dir(tmp_path: Path) -> None:
    assert shared.get_profile_dir(str(tmp_path / 'missing')) is None
    (tmp_path / 'profile_file.txt').write_bytes(b'')  # files never match
    (tmp_path / 'other').mkdir()
    assert shared.get_profile_dir(str(tmp_path)) is None
    (tmp_path / 'profileX').mkdir()  # prefix is 'profile', no underscore needed
    assert shared.get_profile_dir(str(tmp_path)) == str(tmp_path / 'profileX')


def test_get_profile_dir_on_file_returns_none(tmp_path: Path) -> None:
    (tmp_path / 'f').write_bytes(b'')
    assert shared.get_profile_dir(str(tmp_path / 'f')) is None


def test_zip_limits_constants() -> None:
    # B39 fixed: the comment next to MAX_TOTAL_UNCOMPRESSED_SIZE now says 10 MiB, like the value.
    assert (shared.MAX_TOTAL_UNCOMPRESSED_SIZE, shared.MAX_FILE_COUNT, shared.MAX_FILE_SIZE) == (10 * MIB, 256, MIB)


def test_zip_directory_entries_golden(tmp_path: Path) -> None:
    out = tmp_path / 'out.zip'
    shared.zip_directory(str(SAMPLE_TREE), str(out))
    with zipfile.ZipFile(out) as zf:
        infos = sorted(zf.infolist(), key=lambda i: i.filename)
        entries = [
            {'name': i.filename, 'size': i.file_size, 'deflated': i.compress_type == zipfile.ZIP_DEFLATED}
            for i in infos
        ]
    # Entries sit under the source folder's own name; no folder entries are written.
    assert_golden('zip/zip_directory_entries', entries)


def test_zip_directory_drops_empty_folders(tmp_path: Path) -> None:
    src = tmp_path / 'profile_Empty'
    (src / 'empty').mkdir(parents=True)
    (src / 'key1.txt').write_bytes(b'x')
    shared.zip_directory(str(src), str(tmp_path / 'o.zip'))
    with zipfile.ZipFile(tmp_path / 'o.zip') as zf:
        assert zf.namelist() == ['profile_Empty/key1.txt']


def test_zip_unzip_round_trip_is_byte_exact(tmp_path: Path) -> None:
    out_zip = tmp_path / 'p.zip'
    shared.zip_directory(str(SAMPLE_TREE), str(out_zip))
    out_dir = tmp_path / 'temp_dir'
    (out_dir / 'stale').mkdir(parents=True)  # wiped by reset_directory first
    shared.unzip_to_own_directory(str(out_zip), str(out_dir))
    assert sorted(p.name for p in out_dir.iterdir()) == ['backup']
    assert snapshot_tree(out_dir / 'backup') == snapshot_tree(SAMPLE_TREE)
    assert shared.get_profile_dir(str(out_dir / 'backup')) is not None


def _write_zip(path: Path, entries: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)


@pytest.mark.parametrize(
    ('entries', 'message'),
    [
        ({f'p/f{i}.txt': b'' for i in range(257)}, 'Too many files in zip archive'),
        ({f'p/f{i}.bin': bytes(MIB) for i in range(11)}, 'Uncompressed size too large'),
        ({'p/big.bin': bytes(MIB + 1)}, 'File p/big.bin is too large'),
        ({'../evil.txt': b'x'}, 'Unsafe file path detected: ../evil.txt'),
    ],
    ids=['too-many', 'total-size', 'file-size', 'traversal'],
)
def test_unzip_rejects(entries: dict[str, bytes], message: str, tmp_path: Path) -> None:
    _write_zip(tmp_path / 'bad.zip', entries)
    out_dir = tmp_path / 'temp_dir'
    with pytest.raises(Exception, match=message) as info:
        shared.unzip_to_own_directory(str(tmp_path / 'bad.zip'), str(out_dir))
    assert type(info.value) is Exception  # plain Exception, no domain error type
    assert not (tmp_path / 'evil.txt').exists()


def test_unzip_limits_are_inclusive(tmp_path: Path) -> None:
    entries = {f'p/f{i:03}.txt': b'' for i in range(255)}
    entries['p/max.bin'] = bytes(MIB)
    _write_zip(tmp_path / 'ok.zip', entries)
    shared.unzip_to_own_directory(str(tmp_path / 'ok.zip'), str(tmp_path / 'out'))
    assert len(list((tmp_path / 'out' / 'p').iterdir())) == 256


def test_b39_is_safe_path_rejects_sibling_prefix(tmp_path: Path) -> None:
    """B39 fixed: a sibling folder whose name extends the base name is outside the base."""
    base = tmp_path / 'temp_dir'
    assert shared.is_safe_path(str(base), str(base / 'x.txt'))
    assert shared.is_safe_path(str(base), str(base / 'sub' / '..' / 'x.txt'))
    assert shared.is_safe_path(str(base), str(base))
    assert not shared.is_safe_path(str(base), str(tmp_path / 'temp_dirX' / 'evil.txt'))
    assert not shared.is_safe_path(str(base), str(tmp_path / 'temp_dirX'))
    assert not shared.is_safe_path(str(base), str(tmp_path / 'evil.txt'))
    assert not shared.is_safe_path(str(base), str(base / '..' / 'temp_dirX' / 'evil.txt'))


@pytest.mark.skipif(os.name != 'nt', reason='Windows paths: drive letters, case, backslashes')
def test_b39_is_safe_path_windows_forms(tmp_path: Path) -> None:
    """B39 fixed: case and separator differences do not matter; another drive is outside."""
    base = str(tmp_path / 'temp_dir')
    assert shared.is_safe_path(base, base.upper() + '\\x.txt')
    assert shared.is_safe_path(base, base.replace('\\', '/') + '/x.txt')
    assert not shared.is_safe_path(base, base + 'X\\evil.txt')
    other_drive = 'R:\\' if base.upper().startswith('Q:') else 'Q:\\'
    assert not shared.is_safe_path(base, other_drive + 'evil.txt')


def test_b39_sibling_prefix_entry_is_rejected(tmp_path: Path) -> None:
    """B39 fixed: '../temp_dirX/evil.txt' is refused before anything is extracted."""
    _write_zip(tmp_path / 'slip.zip', {'../temp_dirX/evil.txt': b'x'})
    out_dir = tmp_path / 'temp_dir'
    with pytest.raises(Exception, match=r'^Unsafe file path detected: \.\./temp_dirX/evil\.txt$'):
        shared.unzip_to_own_directory(str(tmp_path / 'slip.zip'), str(out_dir))
    assert not (tmp_path / 'temp_dirX').exists()
    assert list(out_dir.iterdir()) == []
