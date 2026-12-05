"""A temp copy of a profile tree without chosen entries, for the MCP server's reads (F4).

``profile_store.load_tree`` opens every link it meets, so the server loads this copy when a tree holds
links that lead out of the root (``tree_tools._escaping_links``). No SDK, no device.
"""

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path


__all__ = ['without_links']

_PROFILE_FOLDER = 'profile'


def _copy_entry(source: Path, target: Path, nowhere: Path) -> None:
    """A file is copied, a folder made empty. A link with no file behind it (dangling, or a loop) becomes a link to ``nowhere``.

    The link text is not copied: a relative one would be resolved from the copy's place, which may reach a file
    outside the root that the original does not.
    """
    if source.is_dir():
        target.mkdir()
        return
    try:
        shutil.copyfile(source, target)
    except OSError:
        if source.exists() or not source.is_symlink():
            raise
        with suppress(OSError):  # no right to make links: the load then sees no file, as for a dangling link
            target.symlink_to(nowhere)


@contextmanager
def without_links(tree: Path, links: list[Path]) -> Iterator[Path]:
    """A temp copy of ``tree`` that leaves out ``links``: its entries and, in each ``profile*`` folder, that folder's.

    Every file at those two levels is copied, whether or not the load reads it. A link that stays inside the
    root is copied as the file or folder it points to. Other folders, and folders inside profile folders, are
    made empty: the load never opens them.
    """
    skip = set(links)
    with tempfile.TemporaryDirectory(prefix='duckypad-mcp-') as tmp:
        copy = Path(tmp) / tree.name
        copy.mkdir()
        nowhere = Path(tmp) / 'nowhere'  # never made
        for entry in tree.iterdir():
            if entry in skip:
                continue
            _copy_entry(entry, copy / entry.name, nowhere)
            if entry.is_dir() and entry.name.lower().startswith(_PROFILE_FOLDER):
                for child in entry.iterdir():
                    if child not in skip:
                        _copy_entry(child, copy / entry.name / child.name, nowhere)
        yield copy
