"""Loader edge cases built by hand: line-ending stripping, missing folders, unreadable files.

``duck_objs`` (profile tree and key files), ``profile_codec`` (the pure
``config.txt`` / ``profile_info.txt`` grammar) and ``profile_store``
(``user_header.txt``) are each pinned on inputs the fixture trees do not hold.
"""

from pathlib import Path

import duck_objs
from profile_codec import parse_config, parse_profile_order, profile_order_skips
from profile_store import read_user_header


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
    assert [p.name for p in duck_objs.build_profile(str(tmp_path))] == ['A', 'C']


# B65: locked as is (docs/tech-debt.md).
def test_profile_info_directory_falls_back_to_legacy_folders(tmp_path: Path) -> None:
    """Suspected bug, kept as-is on purpose: a directory named profile_info.txt is ignored.

    The loader falls back to legacy profile<N>_<name> discovery instead of
    reporting the tree as broken, so profile_<name> folders do not load, and a
    later Save must write profile_info.txt where that directory stands.
    """
    # Suspected bug: no docs/tech-debt.md entry yet; tag it '# B<N>' once one is added.
    (tmp_path / 'profile_info.txt').mkdir()
    folder = tmp_path / 'profile1_A'
    folder.mkdir()
    (folder / 'config.txt').write_bytes(b'z1 a\n')
    assert [p.name for p in duck_objs.build_profile(str(tmp_path))] == ['A']


def test_config_line_ending_in_x_keeps_it(tmp_path: Path) -> None:
    """config.txt lines lose only CR/LF: a key name ending in 'X' keeps it."""
    folder = _write_profile(tmp_path, 'P', 'z1 MAX\r\nz2 BOX\n')
    profile = duck_objs.import_profile_single(str(folder))
    assert [k.name for k in profile.keylist if k is not None] == ['MAX', 'BOX']


def test_profile_info_line_ending_in_x_keeps_it(tmp_path: Path) -> None:
    """profile_info.txt lines lose only CR/LF and spaces: '1 FOX' still finds profile_FOX."""
    (tmp_path / 'profile_info.txt').write_bytes(b'1 FOX\r\n2 Xbox\n')
    _write_profile(tmp_path, 'FOX', 'z1 f\n')
    _write_profile(tmp_path, 'Xbox', 'z1 x\n')
    assert duck_objs.read_profile_order_file(str(tmp_path / 'profile_info.txt')) == [(1, 'FOX'), (2, 'Xbox')]
    assert [p.name for p in duck_objs.build_profile(str(tmp_path))] == ['FOX', 'Xbox']


def test_codec_profile_order_strips_only_spaces_and_line_endings() -> None:
    """parse_profile_order strips ' \\r\\n' around a line, never a trailing letter."""
    assert parse_profile_order(['1 BOX', '2 Xbox\r\n']) == [(1, 'BOX'), (2, 'Xbox')]
    assert profile_order_skips(['1 BOX']) == []


def test_codec_default_halfstep_lines_are_not_lost() -> None:
    """'UPPER_HS 0' / 'LOWER_HS 0' are default values: parsed as nothing to keep, not reported lost (B4)."""
    assert parse_config(['UPPER_HS 0', 'LOWER_HS 0', 'IS_LANDSCAPE 0']).unparsed_lines == ()


# B57: locked as is (docs/tech-debt.md).
def test_unreadable_key_file_reads_as_empty_script(tmp_path: Path) -> None:
    """Suspected data-loss bug, kept as-is on purpose: an unreadable key file loads as ''.

    get_script swallows every read exception and returns '' (never None), so
    the key looks empty in the app and the next Save would blank that key's
    script on the device.
    """
    # Suspected bug: no docs/tech-debt.md entry yet; tag it '# B<N>' once one is added.
    unreadable = tmp_path / 'key1.txt'
    unreadable.mkdir()
    assert duck_objs.get_script(str(unreadable)) == ''


def test_user_header_lines_lose_only_line_endings(tmp_path: Path) -> None:
    """read_user_header strips CR/LF only: lines ending in 'X' keep it."""
    header = tmp_path / 'user_header.txt'
    header.write_bytes(b'DEFINE POS_X 5\nVAR $MAX\r\nSTRING BOX\n')
    assert read_user_header(str(header)) == ['DEFINE POS_X 5', 'VAR $MAX', 'STRING BOX']
