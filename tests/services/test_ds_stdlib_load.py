"""Characterize the fallback stdlib text, ensure_dpds_stdlib and the cache loader."""

import re
from pathlib import Path

import pytest
from compiler.compiler_harness import check_syntax_compile

import ds_stdlib
import dsvm_common
from services.golden import assert_golden_bytes


FIXED_NOW = 1_700_000_000.75


def _expected_written_bytes() -> bytes:
    # B54: written as UTF-8 with LF on every OS (was os.linesep).
    return ds_stdlib.default_stdlib_code.encode('utf-8')


def test_default_stdlib_text_golden() -> None:
    assert_golden_bytes('default_stdlib.txt', ds_stdlib.default_stdlib_code.encode('ascii'))


def test_fallback_stdlib_reads_only_reserved_variables_b33() -> None:
    # B33 fixed: the fallback ABS read _UNSIGNED_MATH, which is not a reserved variable,
    # so any script calling ABS failed to compile. Every _NAME it reads is now reserved.
    underscored = set(re.findall(r'\b_[A-Z][A-Z0-9_]*\b', ds_stdlib.default_stdlib_code))
    assert underscored
    assert underscored <= set(dsvm_common.reserved_variables_dict)


@pytest.mark.parametrize(
    'script', ['USE_STDLIB\nVAR q = ABS(-3)', 'USE_STDLIB\nVAR q = ABS(4)\nVAR m = MIN(q, MAX(1, 2))']
)
def test_fallback_stdlib_abs_compiles_b33(script: str) -> None:
    result = check_syntax_compile(script, [])
    assert (result.is_success, result.error_comment) == (True, '')


def test_fetch_result_names() -> None:
    # The GUI shows ``fetch_result.name`` in the stdlib dialog.
    assert [m.name for m in ds_stdlib.stdlib_fetch_result] == ['SUCCESS', 'TOO_SOON', 'NETWORK_ERROR', 'OTHER_ERROR']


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


def test_open_stdlib_doc_url(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(ds_stdlib, 'open_url_safe', opened.append)
    ds_stdlib.open_stdlib_doc_url()
    assert opened == ['https://github.com/duckyPad/DPDS-Standard-Library/blob/master/README.md']
