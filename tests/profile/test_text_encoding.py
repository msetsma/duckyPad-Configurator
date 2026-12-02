"""B54: profile text files are UTF-8 with LF on every OS; legacy files still load.

Older builds wrote ``profile_info.txt`` and ``user_header.txt`` with the
locale encoding and the platform newline (cp1252 and CRLF on Windows) and read
``config.txt``, ``profile_info.txt`` and ``user_header.txt`` with the locale
encoding. These tests build such legacy trees in ``tmp_path`` and check that
they load as before, that a non-ASCII model survives save and load under any
locale, and that the saved bytes never depend on the platform.
"""

import shutil
from pathlib import Path

import pytest
from profile_services import service_save
from profile_support import (
    LOCALES,
    TREES,
    add_blank_key,
    key_at,
    load_tree,
    locale_encoding,
    make_setting,
    model_snapshot,
    tree_snapshot,
)

from dpconfig.adapters import profile_store, sync_scan, text_io
from dpconfig.adapters.load_report import SkippedPath, SkipReason
from dpconfig.adapters.profile_store import read_user_header
from dpconfig.domain import duck_objs, sync_plan
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO
from dpconfig.service_layer.load_notice import skipped_notice_text


EMULATED = ('cp1252', 'utf8')
LINE_SEPARATOR = chr(0x2028)
HEADER = ('// en-tête ü', 'DEFINE GREETING héllo')


def _to_crlf(root: Path) -> None:
    for path in root.rglob('*.txt'):
        path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))


def _write_legacy_cp1252_tree(root: Path) -> None:
    """What an older build saved on Windows: cp1252 + CRLF for the two root files."""
    (root / 'profile_Café').mkdir(parents=True)
    (root / 'profile_info.txt').write_bytes('1 Café\r\n'.encode('cp1252'))
    (root / 'user_header.txt').write_bytes(''.join(f'{line}\r\n' for line in HEADER).encode('cp1252'))
    (root / 'profile_Café' / 'config.txt').write_bytes('z1 Ünï\nx1 ß\n'.encode('cp1252'))
    (root / 'profile_Café' / 'key1.txt').write_bytes('STRING déjà\n'.encode('cp1252'))


def test_legacy_crlf_tree_loads_like_lf(tmp_path: Path) -> None:
    """CRLF profile_info.txt, user_header.txt, config.txt and key files load exactly like LF.

    The tree is pure ASCII, so the locale codec is never consulted; cp1252 is the
    locale such files came from.
    """
    legacy = tmp_path / 'legacy'
    shutil.copytree(TREES / 'pro_typical', legacy)
    _to_crlf(legacy)
    assert b'\r\n' in (legacy / 'profile_Coding' / 'config.txt').read_bytes()
    before = model_snapshot(*load_tree(TREES / 'pro_typical', True), TREES / 'pro_typical')
    after = model_snapshot(*load_tree(legacy, True, LOCALES['cp1252']), legacy)
    assert after == before


@pytest.mark.parametrize('locale_name', EMULATED)
def test_legacy_cp1252_tree_loads_through_fallback(locale_name: str, tmp_path: Path) -> None:
    """Non-UTF-8 bytes are decoded with the legacy codec (cp1252 under a UTF-8 or cp1252 locale)."""
    _write_legacy_cp1252_tree(tmp_path)
    profiles, setting = load_tree(tmp_path, True, LOCALES[locale_name])
    assert [p.name for p in profiles] == ['Café']
    key = key_at(profiles[0], 0)
    assert (key.name, key.name_line2, key.script) == ('Ünï', 'ß', 'STRING déjà\n')
    assert setting.user_header_line_list == list(HEADER)


def test_legacy_cp1252_tree_is_saved_as_utf8_lf(tmp_path: Path) -> None:
    """Saving a tree loaded through the fallback migrates the root files to UTF-8 with LF."""
    legacy = tmp_path / 'legacy'
    _write_legacy_cp1252_tree(legacy)
    profiles, setting = load_tree(legacy, True, LOCALES['cp1252'])
    out = tmp_path / 'out'
    service_save(profiles, str(out), DP_MODEL_DUCKYPAD_PRO, setting)
    assert (out / 'profile_info.txt').read_bytes() == '1 Café\n'.encode()
    assert (out / 'user_header.txt').read_bytes() == ''.join(f'{line}\n' for line in HEADER).encode()
    assert (out / 'profile_Café' / 'key1.txt').read_bytes() == 'STRING déjà\n'.encode()


def test_utf8_wins_over_legacy_locale(tmp_path: Path) -> None:
    """A valid UTF-8 file is never decoded with the locale codec (the old Windows mis-decoding)."""
    path = tmp_path / 'user_header.txt'
    path.write_bytes('// en-tête 日本\n'.encode())
    with locale_encoding('cp1252'):
        assert read_user_header(str(path)) == ['// en-tête 日本']


def test_undecodable_header_is_unread_and_kept_on_the_device(tmp_path: Path) -> None:
    """B16 (fixed): a header neither UTF-8 nor the legacy codec decodes loads as empty, and the sync keeps the file."""
    (tmp_path / 'user_header.txt').write_bytes(b'\x81\xff\n')
    with locale_encoding('cp1252'):
        assert read_user_header(str(tmp_path / 'user_header.txt')) is None
        loaded = profile_store.load_tree(str(tmp_path), is_dir_for_dp24=True)
    assert loaded.user_header == []
    assert loaded.report.skipped == (SkippedPath('user_header.txt', SkipReason.UNREADABLE),)


def test_undecodable_header_survives_the_save_sync(tmp_path: Path) -> None:
    """B16 (fixed): Save over a model with no header plans no op on the unread user_header.txt.

    The device holds an undecodable root-level header and one profile; the
    backup is what Save writes for the loaded model. Without the load's
    protected paths the plan would delete the header.
    """
    device = tmp_path / 'device'
    (device / 'profile_Main').mkdir(parents=True)
    (device / 'profile_info.txt').write_bytes(b'1 Main\n')
    (device / 'profile_Main' / 'config.txt').write_bytes(b'z1 Hi\n')
    (device / 'profile_Main' / 'key1.txt').write_bytes(b'STRING hi\n')
    (device / 'user_header.txt').write_bytes(b'\x81\xff\n')
    with locale_encoding('cp1252'):
        loaded = profile_store.load_tree(str(device), is_dir_for_dp24=True)
    assert loaded.user_header == []
    backup = tmp_path / 'backup'
    service_save(loaded.profiles, str(backup), DP_MODEL_DUCKYPAD_PRO, make_setting(loaded.user_header))
    assert not (backup / 'user_header.txt').exists()

    unprotected = sync_scan.get_file_sync_ops(str(device), str(backup))
    assert 'user_header.txt' in {sync_plan.op_rel_path(op) for op in unprotected}
    ops = sync_scan.get_file_sync_ops(str(device), str(backup), loaded.report.protected_paths)
    assert 'user_header.txt' not in {sync_plan.op_rel_path(op) for op in ops}
    assert '- user_header.txt (file could not be read)' in skipped_notice_text(loaded.report)


@pytest.mark.parametrize(
    ('preferred', 'expected'), [('UTF-8', 'cp1252'), ('utf8', 'cp1252'), ('cp1252', 'cp1252'), ('cp932', 'cp932')]
)
def test_legacy_encoding_follows_locale(preferred: str, expected: str) -> None:
    with locale_encoding(preferred):
        assert text_io.legacy_encoding() == expected


def _non_ascii_model() -> tuple[list[duck_objs.dp_profile], duck_objs.dp_global_settings]:
    profiles = []
    for name, key_name, script in (('Café', 'Ünï', 'STRING héllo 😀\n'), ('日本', '鍵', 'STRING 日本語\n')):
        profile = duck_objs.dp_profile()
        profile.name = name
        add_blank_key(profile, 0)
        key = key_at(profile, 0)
        key.name = key_name
        key.name_line2 = 'ß€'
        key.script = script
        profiles.append(profile)
    return profiles, make_setting([*HEADER, '// 😀 日本'])


def _text_view(
    profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings
) -> tuple[list[str], list[tuple[str | None, list[tuple[int, str | None, str | None, str, str]]]]]:
    """The text a save writes: header, profile names, key names and scripts (not paths or bytecode)."""
    keys_of = [
        [(i, k.name, k.name_line2, k.script, k.script_on_release) for i, k in enumerate(p.keylist) if k is not None]
        for p in profiles
    ]
    return list(setting.user_header_line_list), [(p.name, keys) for p, keys in zip(profiles, keys_of, strict=True)]


@pytest.mark.parametrize('locale_name', EMULATED)
def test_non_ascii_round_trip_is_lossless(locale_name: str, tmp_path: Path) -> None:
    """load(save(x)) == x for names, header and scripts outside cp1252, under the emulated utf8 and cp1252 locales."""
    profiles, setting = _non_ascii_model()
    expected = _text_view(profiles, setting)
    with locale_encoding(LOCALES[locale_name]):
        service_save(profiles, str(tmp_path / 'first'), DP_MODEL_DUCKYPAD_PRO, setting)
        reloaded, reloaded_setting = load_tree(tmp_path / 'first', True)
        assert _text_view(reloaded, reloaded_setting) == expected
        service_save(reloaded, str(tmp_path / 'second'), DP_MODEL_DUCKYPAD_PRO, reloaded_setting)
    assert tree_snapshot(tmp_path / 'second') == tree_snapshot(tmp_path / 'first')


@pytest.mark.parametrize('locale_name', EMULATED)
def test_saved_bytes_are_utf8_lf_on_every_platform(locale_name: str, tmp_path: Path) -> None:
    """Exact bytes: UTF-8, LF only, whatever the locale and os.linesep."""
    profiles, setting = _non_ascii_model()
    with locale_encoding(LOCALES[locale_name]):
        service_save(profiles, str(tmp_path), DP_MODEL_DUCKYPAD_PRO, setting)
    assert (tmp_path / 'profile_info.txt').read_bytes() == '1 Café\n2 日本\n'.encode()
    assert (tmp_path / 'user_header.txt').read_bytes() == '// en-tête ü\nDEFINE GREETING héllo\n// 😀 日本\n'.encode()
    assert (tmp_path / 'profile_Café' / 'config.txt').read_bytes() == 'z1 Ünï\nx1 ß€\nBG_COLOR 84 22 180\n'.encode()
    for path in tmp_path.rglob('*.txt'):
        assert b'\r' not in path.read_bytes(), path


def test_write_text_keeps_newlines_exactly(tmp_path: Path) -> None:
    """``\\n`` is never translated to os.linesep; a ``\\r`` in the text is written as-is."""
    path = tmp_path / 'f.txt'
    text_io.write_text(path, 'a\nb\r\nc€')
    assert path.read_bytes() == 'a\nb\r\nc€'.encode()
    assert text_io.read_text(path) == 'a\nb\nc€'
    assert list(text_io.open_text_reader(path)) == ['a\n', 'b\n', 'c€']


def test_reader_splits_only_on_newlines(tmp_path: Path) -> None:
    """Like open() iteration: \\r\\n and \\r end a line; \\x0b, \\x0c and U+2028 do not."""
    path = tmp_path / 'f.txt'
    path.write_bytes(f'a\rb\x0bc\x0cd{LINE_SEPARATOR}e\r\n'.encode())
    with path.open(encoding='utf-8') as f:
        expected = list(f)
    assert list(text_io.open_text_reader(path)) == expected == ['a\n', f'b\x0bc\x0cd{LINE_SEPARATOR}e\n']
