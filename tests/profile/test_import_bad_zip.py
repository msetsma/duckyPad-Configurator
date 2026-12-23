"""B97 (fixed): every bad zip a user can pick ends in ``ProfileImportError``; a programming error propagates.

``profile_transfer.import_profile_zip`` used to catch every ``Exception``. Each
archive below makes the unzip path raise one of the errors it now names; the
first test also pins that error (``__cause__``), so the list stays justified.
"""

import io
import struct
import zipfile
import zlib
from collections.abc import Callable
from lzma import LZMAError
from pathlib import Path

import pytest

from dpconfig.adapters import profile_transfer, shared
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO
from dpconfig.domain.domain_errors import ProfileImportError


KEY = 'profile_A/key1.txt'
DATA = b'STRING hello ' * 30
LOCAL_HEADER_SIZE = 30
CENTRAL_HEADER_SIZE = 46


def _zip(method: int = zipfile.ZIP_STORED, name: str = KEY) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', method) as zf:
        zf.writestr(name, DATA)
    return buffer.getvalue()


def _patch(data: bytes, offset: int, new: bytes) -> bytes:
    return data[:offset] + new + data[offset + len(new) :]


def _patch_headers(data: bytes, local_offset: int, new: bytes) -> bytes:
    """Write ``new`` at a local header offset and at the same field of the central entry (2 bytes later)."""
    central = data.index(b'PK\x01\x02')
    return _patch(_patch(data, local_offset, new), central + local_offset + 2, new)


def _corrupt_data(method: int, skip: int = 0) -> bytes:
    """Ten 0xFF bytes over the member's compressed data, ``skip`` bytes in; its headers stay valid."""
    return _patch(_zip(method), LOCAL_HEADER_SIZE + len(KEY) + skip, b'\xff' * 10)


def _bad_utf8_name() -> bytes:
    data = _patch_headers(_zip(), 6, struct.pack('<H', 0x800))
    return _patch(data, data.index(b'PK\x01\x02') + CENTRAL_HEADER_SIZE, b'\xff')


def _negative_offset() -> bytes:
    """A zip64 member offset of 2**64 - 1, which no file can seek to."""
    data = _zip()
    central, end = data.index(b'PK\x01\x02'), data.index(b'PK\x05\x06')
    extra = struct.pack('<HHQ', 1, 8, 2**64 - 1)
    data = _patch(data, central + 30, struct.pack('<H', len(extra)))
    data = _patch(data, central + 42, b'\xff' * 4)
    data = _patch(data, end + 12, struct.pack('<L', end - central + len(extra)))
    return data[:end] + extra + data[end:]


BAD_ZIPS: dict[str, tuple[Callable[[], bytes], type[Exception]]] = {
    'not-a-zip': (lambda: b'not a zip file', zipfile.BadZipFile),
    'empty-file': (lambda: b'', zipfile.BadZipFile),
    'truncated': (lambda: _zip()[:-30], zipfile.BadZipFile),
    'bad-crc': (lambda: _corrupt_data(zipfile.ZIP_STORED), zipfile.BadZipFile),
    'corrupt-deflate': (lambda: _corrupt_data(zipfile.ZIP_DEFLATED), zlib.error),
    'corrupt-bzip2': (lambda: _corrupt_data(zipfile.ZIP_BZIP2), OSError),
    'corrupt-lzma': (lambda: _corrupt_data(zipfile.ZIP_LZMA, skip=4), LZMAError),
    'encrypted': (lambda: _patch_headers(_zip(), 6, b'\x01'), RuntimeError),
    'strong-encryption': (lambda: _patch_headers(_zip(), 6, b'\x40'), NotImplementedError),
    'deflate64': (lambda: _patch_headers(_zip(), 8, b'\x09'), NotImplementedError),
    'too-deep': (lambda: _zip(name='profile_A/' + 'a/' * 30000 + 'x'), RecursionError),
    'name-too-long': (lambda: _zip(name='profile_A/' + 'a' * 5000), OSError),
    'bad-utf8-name': (_bad_utf8_name, UnicodeDecodeError),
    'impossible-offset': (_negative_offset, ValueError),
    'unsafe-path': (lambda: _zip(name='../evil.txt'), ValueError),
    'no-profile-folder': (lambda: _zip(name='other/key1.txt'), ProfileImportError),
}


@pytest.mark.parametrize('name', sorted(BAD_ZIPS))
def test_bad_zip_is_an_import_error(name: str, tmp_path: Path) -> None:
    build, cause = BAD_ZIPS[name]
    archive = tmp_path / 'bad.zip'
    archive.write_bytes(build())
    with pytest.raises(ProfileImportError) as caught:
        profile_transfer.import_profile_zip(str(archive), str(tmp_path / 'temp'), DP_MODEL_DUCKYPAD_PRO)
    assert isinstance(caught.value.__cause__, cause)
    assert str(caught.value) == f'Import Failed:\n\n{caught.value.__cause__}'
    assert not (tmp_path / 'evil.txt').exists()


@pytest.mark.parametrize('name', ['MAX_FILE_COUNT', 'MAX_FILE_SIZE', 'MAX_TOTAL_UNCOMPRESSED_SIZE'])
def test_zip_over_a_limit_is_an_import_error(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shared, name, 0)
    (tmp_path / 'big.zip').write_bytes(_zip())
    with pytest.raises(ProfileImportError, match=r'^Import Failed:\n\n(Too many|File .* too large|Uncompressed)'):
        profile_transfer.import_profile_zip(str(tmp_path / 'big.zip'), str(tmp_path / 'temp'), DP_MODEL_DUCKYPAD_PRO)


def test_missing_zip_is_an_import_error(tmp_path: Path) -> None:
    with pytest.raises(ProfileImportError) as caught:
        profile_transfer.import_profile_zip(str(tmp_path / 'gone.zip'), str(tmp_path / 'temp'), DP_MODEL_DUCKYPAD_PRO)
    assert isinstance(caught.value.__cause__, FileNotFoundError)


def _unzip_raising(error: Exception) -> Callable[[str, str], None]:
    def _unzip(zip_path: str, output_dir: str) -> None:
        del zip_path, output_dir
        raise error

    return _unzip


@pytest.mark.parametrize('error', [EOFError('data ends early'), MemoryError('LZMA dictionary')], ids=['eof', 'memory'])
def test_errors_that_depend_on_the_machine_are_import_errors(
    error: Exception, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real zips raise these only with some Python 3.13 patch releases (EOFError) or little memory (MemoryError)."""
    monkeypatch.setattr(profile_transfer, 'unzip_to_own_directory', _unzip_raising(error))
    with pytest.raises(ProfileImportError) as caught:
        profile_transfer.import_profile_zip('x.zip', str(tmp_path), DP_MODEL_DUCKYPAD_PRO)
    assert caught.value.__cause__ is error


@pytest.mark.parametrize('error', [TypeError('bug'), AttributeError('bug'), KeyError('bug'), AssertionError('bug')])
def test_a_programming_error_propagates(error: Exception, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(profile_transfer, 'unzip_to_own_directory', _unzip_raising(error))
    with pytest.raises(type(error)) as caught:
        profile_transfer.import_profile_zip('x.zip', str(tmp_path), DP_MODEL_DUCKYPAD_PRO)
    assert caught.value is error
