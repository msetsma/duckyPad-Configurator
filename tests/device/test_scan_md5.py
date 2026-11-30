"""scan_md5: the MD5 cache built from the newest backups (used by the 2020 dump)."""

import hashlib
from pathlib import Path

import scan_md5
from device.goldens import assert_golden


def _md5(data: bytes) -> str:
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def _put(root: Path, rel: str, data: bytes) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def _backups(root: Path) -> None:
    for day in range(1, 8):
        stamp = f'2025-01-0{day}T00-00-00'
        _put(root, f'duckyPad_backup_{stamp}/profile_1/key1.txt', f'dp20 day {day}'.encode())
        _put(root, f'duckyPad_Pro_backup_{stamp}/profile_1/key1.txt', f'pro day {day}'.encode())
    # Same content in an older and a newer backup: the older one is iterated last and wins.
    _put(root, 'duckyPad_backup_2025-01-07T00-00-00/shared.txt', b'shared')
    _put(root, 'duckyPad_backup_2025-01-05T00-00-00/nested/deeper/shared.txt', b'shared')
    _put(root, 'some_other_folder/x.txt', b'ignored folder')
    _put(root, 'duckyPad_backup_loose_file.txt', b'ignored file')
    _put(root, 'my_duckyPad_backup_old/x.txt', b'substring match')


def test_md5_dict_selection(tmp_path: Path) -> None:
    root = tmp_path / 'profile_backups'
    _backups(root)
    result = scan_md5.get_md5_dict(str(root))
    rel = {k: Path(v).relative_to(root).as_posix() for k, v in result.items()}
    assert_golden('md5_dict_selection', rel)
    # Only the 5 newest of each kind (reverse lexical sort of the name). "duckyPad_backup"
    # is a substring test, so my_duckyPad_backup_old sorts first and takes one of the 5 slots.
    assert _md5(b'dp20 day 4') in rel
    assert _md5(b'dp20 day 3') not in rel
    assert _md5(b'pro day 3') in rel
    assert _md5(b'pro day 2') not in rel
    assert rel[_md5(b'substring match')] == 'my_duckyPad_backup_old/x.txt'
    assert rel[_md5(b'shared')] == 'duckyPad_backup_2025-01-05T00-00-00/nested/deeper/shared.txt'
    assert _md5(b'ignored folder') not in rel


def test_md5_dict_creates_missing_folder(tmp_path: Path) -> None:
    root = tmp_path / 'a' / 'b'
    assert scan_md5.get_md5_dict(str(root)) == {}
    assert root.is_dir()


def test_md5_helpers(tmp_path: Path) -> None:
    _put(tmp_path, 'x/y/z.bin', b'\x00\x01')
    _put(tmp_path, 'top.txt', b'')
    assert scan_md5.get_md5_str(tmp_path / 'top.txt') == 'd41d8cd98f00b204e9800998ecf8427e'
    files = sorted(Path(p).relative_to(tmp_path).as_posix() for p in scan_md5.list_all_files(tmp_path))
    assert files == ['top.txt', 'x/y/z.bin']


def test_device_backups_are_not_in_the_md5_cache(tmp_path: Path) -> None:
    # Guardrail (data-loss pass): Save also copies the device's tree to
    # <backup>_device_before_save. Those folders stay out of the cache, so it
    # still holds the newest 5 model backups of each kind, as before.
    root = tmp_path / 'profile_backups'
    for day in range(1, 7):
        stamp = f'2025-01-0{day}T00-00-00'
        _put(root, f'duckyPad_backup_{stamp}/profile_1/key1.txt', f'dp20 day {day}'.encode())
        _put(root, f'duckyPad_backup_{stamp}_device_before_save/profile_1/key1.txt', f'device {day}'.encode())
        _put(root, f'duckyPad_Pro_backup_{stamp}_device_before_save/profile_1/key1.txt', f'pro device {day}'.encode())
    result = scan_md5.get_md5_dict(str(root))
    names = {Path(v).relative_to(root).parts[0] for v in result.values()}
    assert names == {f'duckyPad_backup_2025-01-0{day}T00-00-00' for day in range(2, 7)}
