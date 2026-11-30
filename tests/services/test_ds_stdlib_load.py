"""Characterize the fallback stdlib text, ensure_dpds_stdlib and the cache loader."""

import os
from pathlib import Path

import pytest

import ds_stdlib
import dsvm_common
from services.golden import assert_golden_bytes


FIXED_NOW = 1_700_000_000.75


def _expected_written_bytes() -> bytes:
    # Files are written in text mode, so '\n' becomes os.linesep on disk.
    return ds_stdlib.default_stdlib_code.replace('\n', os.linesep).encode('ascii')


def test_default_stdlib_text_golden() -> None:
    assert_golden_bytes('default_stdlib.txt', ds_stdlib.default_stdlib_code.encode('ascii'))


def test_fallback_abs_uses_undefined_unsigned_math_b33() -> None:
    # B33: the fallback ABS reads _UNSIGNED_MATH, which is not a reserved variable.
    assert 'IF _UNSIGNED_MATH == 1' in ds_stdlib.default_stdlib_code
    assert '_UNSIGNED_MATH' not in dsvm_common.reserved_variables_dict


def test_constants() -> None:
    assert ds_stdlib.std_lib_filename_prefix == 'dpds_stdlib'
    assert ds_stdlib.STDLIB_CHECK_INTERVAL_HOURS == 12
    assert [m.name for m in ds_stdlib.stdlib_fetch_result] == ['SUCCESS', 'TOO_SOON', 'NETWORK_ERROR', 'OTHER_ERROR']
    assert [int(m) for m in ds_stdlib.stdlib_fetch_result] == [0, 1, 2, 3]


def test_ensure_creates_dir_and_default_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ds_stdlib.time, 'time', lambda: FIXED_NOW)
    lib_dir = tmp_path / 'a' / 'dpds_libs'
    ds_stdlib.ensure_dpds_stdlib(str(lib_dir))
    assert sorted(p.name for p in lib_dir.iterdir()) == ['dpds_stdlib_1700000000.txt']
    assert (lib_dir / 'dpds_stdlib_1700000000.txt').read_bytes() == _expected_written_bytes()


@pytest.mark.parametrize(
    'existing', ['dpds_stdlib_5.txt', 'dpds_stdlib.txt', 'dpds_stdlib_notanumber.txt', 'dpds_stdlibXYZ.txt']
)
def test_ensure_keeps_any_prefixed_txt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, existing: str) -> None:
    # Any 'dpds_stdlib*.txt' counts as present, even names the loader cannot use.
    monkeypatch.setattr(ds_stdlib.time, 'time', lambda: FIXED_NOW)
    (tmp_path / existing).write_bytes(b'X')
    ds_stdlib.ensure_dpds_stdlib(str(tmp_path))
    assert sorted(p.name for p in tmp_path.iterdir()) == [existing]
    assert (tmp_path / existing).read_bytes() == b'X'


@pytest.mark.parametrize('other', ['dpds_stdlib_1.md', 'stdlib_1.txt', 'DPDS_STDLIB_1.txt'])
def test_ensure_ignores_non_matching_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, other: str) -> None:
    monkeypatch.setattr(ds_stdlib.time, 'time', lambda: FIXED_NOW)
    (tmp_path / other).write_bytes(b'X')
    ds_stdlib.ensure_dpds_stdlib(str(tmp_path))
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([other, 'dpds_stdlib_1700000000.txt'])


def test_load_picks_numerically_newest(tmp_path: Path) -> None:
    (tmp_path / 'dpds_stdlib_9.txt').write_bytes(b'nine\n')
    (tmp_path / 'dpds_stdlib_10.txt').write_bytes(b'ten\r\nline2\n')
    (tmp_path / 'dpds_stdlib_99999999999.md').write_bytes(b'wrong ext\n')
    (tmp_path / 'dpds_stdlib_abc.txt').write_bytes(b'not int\n')
    (tmp_path / 'dpds_stdlib.txt').write_bytes(b'no stamp\n')
    assert ds_stdlib.get_latest_stdlib_lines(str(tmp_path)) == ['ten', 'line2']


def test_load_reads_utf8(tmp_path: Path) -> None:
    (tmp_path / 'dpds_stdlib_1.txt').write_bytes('// café\n'.encode())
    assert ds_stdlib.get_latest_stdlib_lines(str(tmp_path)) == ['// café']


def test_load_accepts_negative_and_padded_stamps(tmp_path: Path) -> None:
    (tmp_path / 'dpds_stdlib_-5.txt').write_bytes(b'neg\n')
    (tmp_path / 'dpds_stdlib_007.txt').write_bytes(b'seven\n')
    assert ds_stdlib.get_latest_stdlib_lines(str(tmp_path)) == ['seven']


@pytest.mark.parametrize('setup', ['empty', 'missing', 'only_unusable', 'bad_utf8'])
def test_load_falls_back_to_default(tmp_path: Path, setup: str) -> None:
    lib_dir = tmp_path / 'libs'
    if setup != 'missing':
        lib_dir.mkdir()
    if setup == 'only_unusable':
        (lib_dir / 'dpds_stdlib.txt').write_bytes(b'x\n')
        (lib_dir / 'dpds_stdlibXYZ.txt').write_bytes(b'x\n')
    if setup == 'bad_utf8':
        (lib_dir / 'dpds_stdlib_1.txt').write_bytes(b'\xff\xfe\xfa\n')
    expected = ds_stdlib.default_stdlib_code.splitlines()
    assert ds_stdlib.get_latest_stdlib_lines(str(lib_dir)) == expected


def test_ensure_then_load_round_trips_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ds_stdlib.time, 'time', lambda: FIXED_NOW)
    ds_stdlib.ensure_dpds_stdlib(str(tmp_path))
    assert ds_stdlib.get_latest_stdlib_lines(str(tmp_path)) == ds_stdlib.default_stdlib_code.splitlines()


def test_open_stdlib_doc_url(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(ds_stdlib, 'open_url_safe', opened.append)
    ds_stdlib.open_stdlib_doc_url()
    assert opened == ['https://github.com/duckyPad/DPDS-Standard-Library/blob/master/README.md']
