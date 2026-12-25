"""Edits saved to a device, and what a Save that stopped part way may leave of them (B114)."""

from collections.abc import Collection, Mapping
from pathlib import Path, PurePosixPath
from types import MappingProxyType


__all__ = ['CASES', 'INFO', 'assert_whole_profiles', 'read_folders', 'read_tree', 'reset_tree', 'write_tree']

Tree = Mapping[str, bytes]
INFO = 'profile_info.txt'


def _profile(name: str, mark: bytes, keys: int = 2) -> dict[str, bytes]:
    files = {f'profile_{name}/config.txt': b''.join(b'z%d %s\n' % (n, mark) for n in range(1, keys + 1))}
    for number in range(1, keys + 1):
        files |= {f'profile_{name}/key{number}.txt': b'STRING ' + mark, f'profile_{name}/key{number}.dsb': mark * 70}
    return files


_ONE, _TWO, _THREE = _profile('One', b'one'), _profile('Two', b'two'), _profile('Three', b'three')
_OLD: Tree = MappingProxyType(
    {'user_header.txt': b'DEFINE A 1\n', INFO: b'1 One\n2 Two\n3 Three\n', **_ONE, **_TWO, **_THREE}
)

_TWO_KEY_2 = frozenset({'profile_Two/key2.txt', 'profile_Two/key2.dsb'})


def _edited(changes: Tree, without: str = '//') -> Tree:
    """``_OLD`` without the files of profile ``without``, then ``changes``."""
    return {k: v for k, v in _OLD.items() if not k.startswith(f'profile_{without}/')} | dict(changes)


# name -> (tree on the device, tree Save writes)
CASES: Mapping[str, tuple[Tree, Tree]] = MappingProxyType(
    {
        'rename': (_OLD, _edited({INFO: b'1 One\n2 New\n3 Three\n', **_profile('New', b'two')}, 'Two')),
        'add_two': (
            _OLD,
            _edited(
                {INFO: b'1 One\n2 Two\n3 Three\n4 N1\n5 N2\n', **_profile('N1', b'n1'), **_profile('N2', b'n2', 3)}
            ),
        ),
        'insert_shifts_numbers': (_OLD, _edited({INFO: b'1 One\n2 Mid\n3 Two\n4 Three\n', **_profile('Mid', b'mid')})),
        'swap_numbers': (_OLD, _edited({INFO: b'1 Two\n2 One\n3 Three\n'})),
        'edit_two': (_OLD, _edited({**_profile('One', b'one!'), **_profile('Three', b'three!')})),
        'remove_key': (
            _OLD,
            {path: content for path, content in _OLD.items() if path not in _TWO_KEY_2}
            | {'profile_Two/config.txt': b'z1 two\n'},
        ),
        'delete': (_OLD, _edited({INFO: b'1 One\n2 Three\n'}, 'Two')),
        'rename_and_edit': (
            _OLD,
            _edited(
                {
                    INFO: b'1 New\n2 Two\n3 Three\n',
                    'user_header.txt': b'DEFINE A 2\n',
                    **_profile('New', b'one!'),
                    **_profile('Two', b'two!', 3),
                },
                'One',
            ),
        ),
    }
)


def write_tree(root: Path, files: Tree) -> Path:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def reset_tree(root: Path, files: Tree, folders: Collection[str] = ()) -> Path:
    """Make ``root`` hold only ``files`` and the (maybe empty) ``folders``, as a new folder would.

    A sweep calls this at each step in place of a new folder: it writes only what the last step changed.
    """
    wanted = {*folders, *(parent.as_posix() for path in files for parent in PurePosixPath(path).parents)}
    for path in sorted(root.rglob('*'), reverse=True):  # what is in a folder comes before the folder
        name = path.relative_to(root).as_posix()
        if path.is_dir():
            if name not in wanted:
                path.rmdir()
        elif name not in files:
            path.unlink()
    for name in folders:
        (root / name).mkdir(parents=True, exist_ok=True)
    left = read_tree(root)
    return write_tree(root, {name: content for name, content in files.items() if left.get(name) != content})


def read_folders(root: Path) -> list[str]:
    return [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_dir()]


def read_tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def _folder(files: Tree, name: str) -> dict[str, bytes]:
    return {path: content for path, content in files.items() if path.startswith(f'profile_{name}/')}


def assert_whole_profiles(case: str, info: bytes, loaded: Mapping[str, Tree]) -> None:
    """Every listed profile is ``loaded``, and one that exists in only one of the trees is complete.

    ``loaded`` maps a profile name to the files of its folder. ``info`` is the
    ``profile_info.txt`` found, which must be the old or the new one.
    """
    old, new = CASES[case]
    listed = [line.split(b' ', 1)[1].decode() for line in info.splitlines()]
    assert info in {old[INFO], new[INFO]}
    assert sorted(loaded) == sorted(listed)
    for name, files in loaded.items():
        before, after = _folder(old, name), _folder(new, name)
        if not before or not after:
            assert files == (before or after), f'{name} is not complete'
        else:
            assert set(files) >= set(before) & set(after)
