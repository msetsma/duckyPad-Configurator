"""Loader edge cases built by hand: line-ending stripping, missing folders, unreadable files.

``profile_reader`` (profile tree and key files), ``profile_codec`` (the pure
``config.txt`` / ``profile_info.txt`` grammar) and ``profile_store``
(``user_header.txt``) are each pinned on inputs the fixture trees do not hold.
"""

from pathlib import Path

import pytest

from dpconfig.adapters import profile_reader
from dpconfig.adapters.profile_store import read_user_header
from dpconfig.domain.domain_errors import ProfileLoadError
from dpconfig.domain.profile_codec import parse_config, parse_profile_order, profile_order_skips


def _write_profile(root: Path, name: str, config: str) -> Path:
    folder = root / f'profile_{name}'
    folder.mkdir(parents=True)
    (folder / 'config.txt').write_bytes(config.encode('utf-8'))
    return folder


def test_missing_listed_folder_skips_only_that_profile(tmp_path: Path) -> None:
    """A profile_info.txt entry without its folder is skipped; the entries after it still load."""
    (tmp_path / 'profile_info.txt').write_bytes(b'1 A\n2 Gone\n3 C\n')
    _write_profile(tmp_path, 'A', 'z1 a\n')
    _write_profile(tmp_path, 'C', 'z1 c\n')
    assert [p.name for p in profile_reader.build_profile(str(tmp_path))] == ['A', 'C']


def test_profile_info_directory_fails_the_load(tmp_path: Path) -> None:
    """B65 fixed: a folder named profile_info.txt fails the load with a clear error.

    The loader used to fall back to legacy profile<N>_<name> discovery, so the
    profile_<name> folders did not load and the next Save had to write
    profile_info.txt where that folder stands.
    """
    (tmp_path / 'profile_info.txt').mkdir()
    folder = tmp_path / 'profile1_A'
    folder.mkdir()
    (folder / 'config.txt').write_bytes(b'z1 a\n')
    with pytest.raises(ProfileLoadError, match=r'profile_info\.txt is a folder, not a file'):
        profile_reader.build_profile(str(tmp_path))


def test_profile_info_folder_dialog_uses_native_separators_b71(tmp_path: Path) -> None:
    """B71: since step L1c the B65 dialog path is built with pathlib, so a root given with '/' shows native separators."""
    (tmp_path / 'profile_info.txt').mkdir()
    with pytest.raises(ProfileLoadError) as raised:
        profile_reader.build_profile(tmp_path.as_posix())
    assert str(tmp_path / 'profile_info.txt') in str(raised.value)


def test_config_line_ending_in_x_keeps_it(tmp_path: Path) -> None:
    """config.txt lines lose only CR/LF: a key name ending in 'X' keeps it."""
    folder = _write_profile(tmp_path, 'P', 'z1 MAX\r\nz2 BOX\n')
    profile = profile_reader.import_profile_single(str(folder))
    assert [k.name for k in profile.keylist if k is not None] == ['MAX', 'BOX']


def test_profile_info_line_ending_in_x_keeps_it(tmp_path: Path) -> None:
    """profile_info.txt lines lose only CR/LF and spaces: '1 FOX' still finds profile_FOX."""
    (tmp_path / 'profile_info.txt').write_bytes(b'1 FOX\r\n2 Xbox\n')
    _write_profile(tmp_path, 'FOX', 'z1 f\n')
    _write_profile(tmp_path, 'Xbox', 'z1 x\n')
    assert profile_reader.read_profile_order_file(str(tmp_path / 'profile_info.txt')) == [(1, 'FOX'), (2, 'Xbox')]
    assert [p.name for p in profile_reader.build_profile(str(tmp_path))] == ['FOX', 'Xbox']


def test_codec_profile_order_strips_only_spaces_and_line_endings() -> None:
    """parse_profile_order strips ' \\r\\n' around a line, never a trailing letter."""
    assert parse_profile_order(['1 BOX', '2 Xbox\r\n']) == [(1, 'BOX'), (2, 'Xbox')]
    assert profile_order_skips(['1 BOX']) == []


def test_codec_default_halfstep_lines_are_not_lost() -> None:
    """'UPPER_HS 0' / 'LOWER_HS 0' are default values: parsed as nothing to keep, not reported lost (B4)."""
    assert parse_config(['UPPER_HS 0', 'LOWER_HS 0', 'IS_LANDSCAPE 0']).unparsed_lines == ()


def test_unreadable_key_file_raises_instead_of_reading_as_empty(tmp_path: Path) -> None:
    """B57 fixed: get_script no longer turns a read error into '' (a missing file still reads as '')."""
    unreadable = tmp_path / 'key1.txt'
    unreadable.mkdir()
    # A folder: IsADirectoryError on macOS and Linux, PermissionError on Windows.
    with pytest.raises((IsADirectoryError, PermissionError)):
        profile_reader.get_script(str(unreadable))
    assert profile_reader.get_script(str(tmp_path / 'key2.txt')) == ''


def test_key_with_an_unreadable_file_is_not_loaded(tmp_path: Path) -> None:
    """B57 fixed: a key whose press or release file cannot be read is left out of the model.

    Its config.txt lines go to the lost lines and the file to
    ``unreadable_key_files``, so the load report protects the key's files
    and the next Save does not write an empty script over them.
    """
    folder = _write_profile(tmp_path, 'P', 'z1 first\nSWCOLOR_1 1 2 3\nz2 second\nz3 third\nab 1\n')
    (folder / 'key1.txt').mkdir()
    (folder / 'key2.txt').write_bytes(b'STRING two\n')
    (folder / 'key3-release.txt').mkdir()
    profile = profile_reader.import_profile_single(str(folder))
    assert profile.keylist[0] is None
    assert profile.keylist[2] is None
    assert profile.keylist[1] is not None
    assert profile.keylist[1].script == 'STRING two\n'
    assert profile.unreadable_key_files == ('key1.txt', 'key3-release.txt')
    assert profile.unparsed_config_lines == ((1, 'z1 first'), (2, 'SWCOLOR_1 1 2 3'), (4, 'z3 third'), (5, 'ab 1'))


def test_user_header_lines_lose_only_line_endings(tmp_path: Path) -> None:
    """read_user_header strips CR/LF only: lines ending in 'X' keep it."""
    header = tmp_path / 'user_header.txt'
    header.write_bytes(b'DEFINE POS_X 5\nVAR $MAX\r\nSTRING BOX\n')
    assert read_user_header(str(header)) == ['DEFINE POS_X 5', 'VAR $MAX', 'STRING BOX']
