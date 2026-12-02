"""Characterize the exact edges of shared.unzip_to_own_directory and shared.delete_path.

tests/sync/test_shared_fs.py covers the main cases; this file adds what it
leaves open: the exact rejection text (the import dialog shows it as is), the
inclusive total-size limit, and that deleting a folder goes on past a file it
cannot delete.
"""

import os
import re
import zipfile
from pathlib import Path

import pytest

from dpconfig.adapters import shared


MIB = 1024 * 1024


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
def test_unzip_rejection_text_is_exact(entries: dict[str, bytes], message: str, tmp_path: Path) -> None:
    _write_zip(tmp_path / 'bad.zip', entries)
    with pytest.raises(Exception, match=f'^{re.escape(message)}$'):
        shared.unzip_to_own_directory(str(tmp_path / 'bad.zip'), str(tmp_path / 'out'))


def test_unzip_total_size_limit_is_inclusive(tmp_path: Path) -> None:
    """Exactly MAX_TOTAL_UNCOMPRESSED_SIZE (10 x 1 MiB) is accepted."""
    entries = {f'p/f{i}.bin': bytes(MIB) for i in range(10)}
    assert sum(len(v) for v in entries.values()) == shared.MAX_TOTAL_UNCOMPRESSED_SIZE
    _write_zip(tmp_path / 'ok.zip', entries)
    shared.unzip_to_own_directory(str(tmp_path / 'ok.zip'), str(tmp_path / 'out'))
    assert len(list((tmp_path / 'out' / 'p').iterdir())) == 10


def test_delete_path_dir_skips_undeletable_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """rmtree runs with ignore_errors=True: one locked file does not stop the rest, and nothing raises."""
    folder = tmp_path / 'd'
    folder.mkdir()
    for name in ('a', 'b', 'c', 'd', 'e'):
        (folder / name).write_bytes(b'x')
    # Lock the first-listed entry: NTFS lists alphabetically, ext4/APFS do not.
    with os.scandir(folder) as it:
        locked = next(it).name
    real_unlink = os.unlink

    def _unlink(path: str | os.PathLike[str], *, dir_fd: int | None = None) -> None:
        if Path(path).name == locked:
            raise PermissionError('locked')
        real_unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, 'unlink', _unlink)
    shared.delete_path(folder)
    assert [p.name for p in folder.iterdir()] == [locked]


def test_delete_path_shows_the_error_on_the_console(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / 'f.txt'
    file.write_bytes(b'x')

    def _unlink(_path: Path) -> None:
        raise PermissionError('100% locked')

    monkeypatch.setattr(Path, 'unlink', _unlink)
    shared.delete_path(file)
    assert capsys.readouterr().out == 'delete_path: 100% locked\n'
