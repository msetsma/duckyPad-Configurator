"""B68: a key with no name survives load -> save -> load without a ``z<N> None`` line.

A ``config.txt`` can create key N with an ``x<N>``, ``ab N``, ``dr N`` or
``SWCOLOR_<N>`` line and no ``z<N>`` line, or with a bare ``z<N>``; such a key
loads with ``name = None``. Save used to write the literal ``z<N> None``, which
the next load (and the firmware) read as the name ``'None'``. The firmware
reads a missing ``z`` line or ``z<N> `` as an empty name and dims the key, so
Save now writes no ``z`` line when the key writes another line, and ``z<N> ``
when it writes nothing else. A second save is byte-identical to the first.
"""

from pathlib import Path

from profile_services import service_save
from profile_support import TARGETS, key_at, load_tree, make_setting

import duck_objs


SCRIPT = 'STRING hi\n'


def _make_tree(root: Path, config_lines: list[str], key_numbers: range) -> Path:
    profile = root / 'profile_Main'
    profile.mkdir(parents=True)
    (root / 'profile_info.txt').write_text('1 Main\n', encoding='utf-8', newline='\n')
    (profile / 'config.txt').write_text(''.join(f'{line}\n' for line in config_lines), encoding='utf-8', newline='\n')
    for number in key_numbers:
        (profile / f'key{number}.txt').write_text(SCRIPT, encoding='utf-8', newline='\n')
    return root


def _save(profiles: list[duck_objs.dp_profile], out_dir: Path) -> dict[str, bytes]:
    service_save(profiles, str(out_dir), TARGETS['pro'], make_setting())
    return {
        path.relative_to(out_dir).as_posix(): path.read_bytes() for path in sorted(out_dir.rglob('*')) if path.is_file()
    }


def _save_twice(tree: Path, tmp_path: Path) -> tuple[dict[str, bytes], dict[str, bytes], list[duck_objs.dp_profile]]:
    profiles, _ = load_tree(tree, is_dir_for_dp24=True)
    first = _save(profiles, tmp_path / 'first')
    reloaded, _ = load_tree(tmp_path / 'first', is_dir_for_dp24=True)
    second = _save(reloaded, tmp_path / 'second')
    return first, second, reloaded


def test_nameless_keys_with_other_lines_save_without_a_z_line(tmp_path: Path) -> None:
    config = ['z1 Named', 'x3 foo', 'ab 3', 'dr 3', 'SWCOLOR_3 1 2 3', 'x4 line2', 'ab 5', 'dr 6', 'SWCOLOR_7 9 9 9']
    tree = _make_tree(tmp_path / 'tree', config, range(1, 8))
    first, second, reloaded = _save_twice(tree, tmp_path)
    config_text = first['profile_Main/config.txt'].decode('utf-8')
    assert 'None' not in config_text
    assert config_text == (
        'z1 Named\nx3 foo\nab 3\ndr 3\nx4 line2\nab 5\ndr 6\nBG_COLOR 84 22 180\nSWCOLOR_3 1 2 3\nSWCOLOR_7 9 9 9\n'
    )
    assert second == first
    profile = reloaded[0]
    assert key_at(profile, 0).name == 'Named'
    for slot in range(2, 7):
        assert key_at(profile, slot).name is None
    assert (key_at(profile, 2).name_line2, key_at(profile, 2).color) == ('foo', (1, 2, 3))


def test_bare_z_line_key_saves_as_an_empty_z_line(tmp_path: Path) -> None:
    tree = _make_tree(tmp_path / 'tree', ['z2 Two', 'z1'], range(1, 3))
    profiles, _ = load_tree(tree, is_dir_for_dp24=True)
    assert key_at(profiles[0], 0).name is None
    first, second, reloaded = _save_twice(tree, tmp_path)
    config_text = first['profile_Main/config.txt'].decode('utf-8')
    assert 'None' not in config_text
    assert config_text == 'z1 \nz2 Two\nBG_COLOR 84 22 180\n'
    assert second == first
    # The key stays in the model with the empty name the firmware reads.
    assert key_at(reloaded[0], 0).name == ''
    assert key_at(reloaded[0], 0).script == SCRIPT
