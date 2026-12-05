"""The MCP server's root folder and write guards: every path it reads or writes stays under the root (F4).

Owner decision 2026-12-04: the server never writes to a device or into the app's data folder, and every
folder and file it opens, followed through its symlinks, must be inside the root the user named. A refusal
raises ``RefusedError`` and names paths under the root only (``shown``, ``shorten``): ``"."`` is the root itself.
"""

import os
import re
import tempfile
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from dpconfig.adapters import volume_label
from dpconfig.adapters.text_io import write_text
from dpconfig.service_layer.app_config import ENV_MSC_MOUNTPOINT


__all__ = [
    'RefusedError',
    'Workspace',
    'device_drive_name',
    'escaping_links',
    'existing_tree',
    'inside_root',
    'refuse_escaping_links',
    'relative',
    'shorten',
    'shown',
    'under_root',
    'writable',
    'writable_tree',
    'write',
]

# The label drive_wait.msc_disk_label gives the Pro's drive: DP<model>_<serial, 4 hex digits>.
_DRIVE_LABEL = re.compile(r'DP\d+_[0-9A-F]{4}', re.IGNORECASE)
# The process umask, read once at import (single-threaded then): a written file gets the mode open() would give it.
_UMASK = os.umask(0)
os.umask(_UMASK)


class RefusedError(Exception):
    """A call the server refuses; the message says why and what to do instead."""


@dataclass(frozen=True)
class Workspace:
    """The root folder the user named, and what the server reads outside it.

    ``app_data`` is the app's data folder (``shared.app_save_path``), never written; ``stdlib_dir`` the
    app's stdlib cache (``shared.ext_lib_path``), only read; ``label_of`` gives the volume label of a
    path's drive (Windows only; tests replace it).
    """

    root: Path
    app_data: str
    stdlib_dir: str
    label_of: Callable[[str], str | None] = volume_label.volume_label


def under_root(ws: Workspace, real: Path) -> Path | None:
    """The path of ``real`` below the root, or None when it is not inside.

    The test is on identity (``samefile`` of ``real`` and each of its parents with the root), so a root
    given in other letter case than the folder has, or through a firmlink (``/System/Volumes/Data``), still
    holds the paths that lead into it. It does not lower-case the paths, as ``_path_text`` does for the
    mount-point match: that would let ``/data/Root`` pass for ``/data/root`` on a case-sensitive file system.
    """
    root = ws.root.resolve()
    if real.is_relative_to(root):
        return real.relative_to(root)
    return next((real.relative_to(p) for p in (real, *real.parents) if _same_folder(root, p)), None)


def _same_folder(first: Path, second: Path) -> bool:
    try:
        return first.samefile(second)
    except OSError:  # a path that is not there is not the root
        return False


def inside_root(ws: Workspace, path: Path, given: str, hint: str | None = None) -> Path:
    """``path`` with every symlink followed; refused when that leads out of the root."""
    try:
        real = path.resolve()
    except OSError as e:
        raise RefusedError(f'{given!r} cannot be resolved ({e}).') from e
    if under_root(ws, real) is None:
        raise RefusedError(
            f'{given!r} is outside the root folder. ' + (hint or 'Give a folder under it, or "." for the root.')
        )
    return real


def _tree_path(ws: Workspace, tree: str) -> Path:
    return inside_root(ws, ws.root / tree, tree)


def existing_tree(ws: Workspace, tree: str) -> Path:
    path = _tree_path(ws, tree)
    if not path.is_dir():
        raise RefusedError(f'There is no folder {shown(ws, path)}. Give a profile tree folder under the root.')
    return path


def _escapes(ws: Workspace, entry: Path) -> bool:
    """True when the real path of ``entry`` is outside the root.

    Every entry is resolved, not only those ``is_symlink`` reports: a Windows junction is not one for Python
    and the load follows it all the same.
    """
    try:
        inside_root(ws, entry, entry.name)
    except RefusedError:
        return True
    return False


def escaping_links(ws: Workspace, tree: Path) -> list[Path]:
    """The links in ``tree`` and in its ``profile*`` folders that lead out of the root, sorted.

    These are the entries ``profile_store.load_tree`` and ``load_report.scan_load`` touch: the tree's own
    entries and the entries of each profile folder. A folder that links out is not looked into; a folder
    that cannot be listed is left to the load, which meets the same error and says so.
    """
    found: list[Path] = []
    try:
        entries = sorted(tree.iterdir())
    except OSError:
        return found
    for entry in entries:
        if _escapes(ws, entry):
            found.append(entry)
        elif entry.is_dir() and entry.name.lower().startswith('profile'):
            try:
                found += [child for child in sorted(entry.iterdir()) if _escapes(ws, child)]
            except OSError:
                continue
    return found


def _link_text(ws: Workspace, link: Path) -> str:
    return f'{relative(ws, link)} (a symlink to {link.resolve()})'


def refuse_escaping_links(ws: Workspace, tree: Path) -> None:
    links = escaping_links(ws, tree)
    if links:
        raise RefusedError(
            f'The profile tree {shown(ws, tree)} has symlinks that lead outside the root folder, so this '
            f'server does not read or write it: {"; ".join(_link_text(ws, link) for link in links)}. '
            'Ask the user to remove these links, or to point them at files inside the root.'
        )


def device_drive_name(path: Path, label_of: Callable[[str], str | None], mountpoint: str | None) -> str | None:
    """The part of ``path`` (a folder name, or its drive's label) that names a duckyPad drive; None if none does.

    The match is the one the app uses to find the drive: a label ``DP<model>_<serial>``, or the
    ``DUCKYPAD_MS_MOUNTPOINT`` text, anywhere in a name or in the whole path (the app matches it
    against the whole mount point, ``hid_op.get_duckypad_drive_mac``), ignoring case.
    """
    names = [*path.parts, label_of(str(path)) or '', str(path)]
    wanted = _path_text(mountpoint or '')
    for name in names:
        if _DRIVE_LABEL.search(name) or (wanted and wanted in _path_text(name)):
            return name
    return None


def _path_text(text: str) -> str:
    """``text`` in NFC (APFS opens NFC and NFD names as one), lower case, with the OS's separators (``/`` and ``\\`` both on Windows), for the mount-point match."""
    text = unicodedata.normalize('NFC', text.strip())
    return os.path.normcase(os.path.normpath(text)).lower() if text else ''


def writable(ws: Workspace, path: Path, given: str) -> Path:
    """``path`` with every symlink followed, after the folder-only rule (owner decision 2026-12-04).

    Every write goes through here, for the tree folder and for each file and folder it writes, so a
    symlink inside the tree cannot lead a write out of the root, onto a drive or into the app's data.
    """
    path = inside_root(ws, path, given)
    mountpoint = os.environ.get(ENV_MSC_MOUNTPOINT)
    if mountpoint and not mountpoint.strip():
        # The app takes a blank value as set, and its stripped text then matches every mount point.
        raise RefusedError(
            f'{ENV_MSC_MOUNTPOINT} is blank (only whitespace), so this server cannot tell which folder is the '
            "duckyPad drive. Unset it, or set it to the drive's mount point."
        )
    drive = device_drive_name(path, ws.label_of, mountpoint)
    if drive is not None:
        which = f'its path matches {ENV_MSC_MOUNTPOINT}' if drive == str(path) else repr(drive)
        raise RefusedError(
            f'{shown(ws, path)} looks like a mounted duckyPad drive ({which}). This server never writes to a device. '
            'Write to a local folder. To put a Pro profile on the pad, zip its profile_<name> folder, then in the '
            'duckyPad Configurator Connect the pad, Import the zip and Save. Import reads the Pro layout: for a '
            '"2020" tree, follow the 2020 steps in the server instructions instead.'
        )
    if path.is_relative_to(Path(ws.app_data).resolve()):
        raise RefusedError(
            f'{shown(ws, path)} is inside the duckyPad Configurator data folder (backups and the duckyPad 2020 mirror). '
            'Write to another folder.'
        )
    return path


def writable_tree(ws: Workspace, tree: str) -> Path:
    return writable(ws, ws.root / tree, tree)


def write(ws: Workspace, path: Path, content: str | bytes) -> str:
    """Write one file after ``writable``; text as UTF-8 with LF (``text_io``). Returns its path under the root.

    The content goes to a new file in the same folder, renamed onto the target: a hard link from the tree
    to a file outside it is replaced, not written through, and so is a symlink put in place after the check.
    """
    real = writable(ws, path, relative(ws, path))
    fd, tmp = tempfile.mkstemp(prefix=f'.{real.name}.', suffix='.tmp', dir=real.parent)
    os.close(fd)
    try:
        Path(tmp).chmod(0o666 & ~_UMASK)
        if isinstance(content, str):
            write_text(tmp, content)
        else:
            Path(tmp).write_bytes(content)
        Path(tmp).replace(real)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)  # only the server's own temp file
        raise
    return relative(ws, path)


def relative(ws: Workspace, path: Path) -> str:
    under = under_root(ws, path)
    return str(path) if under is None else under.as_posix()


def shown(ws: Workspace, path: Path) -> str:
    """``path`` as a refusal names it: under the root, quoted; the root itself is ``'.' (the root folder)``."""
    under = relative(ws, path)
    return "'.' (the root folder)" if under == '.' else repr(under)


def shorten(ws: Workspace, text: str) -> str:
    """``text`` with the root's own path taken out of the paths in it, for messages the server passes on.

    ``<root>/a/b`` becomes ``a/b`` and the root alone ``.``, so a refusal names the tree-relative path only and keeps
    the user's folder names out of the agent's transcript.
    """
    roots = {str(ws.root), str(ws.root.resolve())}
    roots |= {root.replace('\\', '\\\\') for root in roots}  # OSError quotes a Windows path with doubled backslashes
    for root in sorted(roots, key=len, reverse=True):
        text = re.sub(re.escape(root) + r'[\\/]+', '', text)
        text = re.sub(re.escape(root) + r'(?![\w.-])', '.', text)
    return text
