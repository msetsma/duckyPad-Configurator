"""F10: delete old Save backups from ``profile_backups/`` after a successful Save, without Tk.

Every Save writes a model backup ``duckyPad_backup_<time>/`` or
``duckyPad_Pro_backup_<time>/`` (``profile_store.make_backup_dir_name``) and a
copy of the device's tree next to it, ``<name>_device_before_save/`` or
``<name>_<n>_device_before_save/`` (``device_backup``). The policy:

- keep the newest ``keep`` model backups, both pad types counted together;
- also keep the newest ``MIN_KEPT_PER_MODEL`` model backups of each pad type,
  whatever ``keep`` is: ``scan_md5`` reads them as the 2020 dump's MD5 cache;
- also keep the newest ``keep`` by folder time (mtime), so a clock set back or
  a time zone change never ranks the newest Saves as the oldest names;
- also keep the backups in use (``in_use``): the one the Save just wrote, and
  a backup folder (or one of its device copies) opened as the local folder;
- a device copy goes only with its model backup (same name prefix); a device
  copy whose model backup is gone is left alone;
- any other name, file, symlink or junction in the folder is left alone.

``plan_prune`` is the pure plan; ``prune_backups`` lists the folder, deletes
with ``sync_exec.delete_tree`` (it never follows a link, B101) and logs each
failure instead of raising it.
"""

import os
import re
from collections.abc import Collection, Iterable, Mapping
from pathlib import Path

from dpconfig.adapters.console_log import console
from dpconfig.adapters.device_backup import DEVICE_BACKUP_SUFFIX
from dpconfig.adapters.sync_exec import delete_tree
from dpconfig.domain.domain_errors import DuckypadError


__all__ = ['MIN_KEPT_PER_MODEL', 'plan_prune', 'prune_backups']

MIN_KEPT_PER_MODEL = 5

_MODEL = r'(?P<model>(?P<prefix>duckyPad_backup|duckyPad_Pro_backup)_(?P<time>\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}))'
_MODEL_RE = re.compile(_MODEL, re.ASCII)
_DEVICE_RE = re.compile(rf'{_MODEL}(?:_(?:[2-9]|[1-9]\d+))?{re.escape(DEVICE_BACKUP_SUFFIX)}', re.ASCII)


def _paired_model(name: str) -> str | None:
    """The model backup name a device copy belongs to, None when ``name`` is not a device copy."""
    match = _DEVICE_RE.fullmatch(name)
    return match['model'] if match else None


def _kept_models(models: dict[str, tuple[str, str]], keep: int, mtimes: Mapping[str, float]) -> set[str]:
    """``models`` maps each model backup name to its ``(time, prefix)``."""
    keep = max(keep, 0)
    newest_first = sorted(models, key=lambda name: (models[name], name), reverse=True)
    kept = set(newest_first[:keep])
    timed = [name for name in models if name in mtimes]
    kept.update(sorted(timed, key=lambda name: (mtimes[name], name), reverse=True)[:keep])
    for prefix in {prefix for _, prefix in models.values()}:
        kept.update([name for name in newest_first if models[name][1] == prefix][:MIN_KEPT_PER_MODEL])
    return kept


def plan_prune(
    names: Iterable[str], keep: int, in_use: Collection[str] = (), mtimes: Mapping[str, float] | None = None
) -> tuple[str, ...]:
    """The backup folder names to delete, oldest first, each model backup's device copies just before it.

    ``names`` are the folder's entries that are real folders (no links); ``mtimes``
    their modification times, where known. ``in_use`` names folders to keep: a model
    backup, or a device copy, which keeps its model backup and so all its copies.
    """
    names = sorted(names)
    models = {m['model']: (m['time'], m['prefix']) for m in map(_MODEL_RE.fullmatch, names) if m}
    kept = _kept_models(models, keep, mtimes or {}) | {_paired_model(name) or name for name in in_use}
    dropped = sorted((name for name in models if name not in kept), key=lambda name: (models[name], name))
    copies: dict[str, list[str]] = {}
    for name in names:
        model = _paired_model(name)
        if model is not None:
            copies.setdefault(model, []).append(name)
    return tuple(path for model in dropped for path in (*copies.get(model, ()), model))


def _real_folders(root: Path) -> dict[str, float]:
    with os.scandir(root) as entries:
        return {
            e.name: e.stat(follow_symlinks=False).st_mtime
            for e in entries
            if e.is_dir(follow_symlinks=False) and not e.is_junction()
        }


def _top_level_name(root: Path, path: str) -> str | None:
    """The name of the entry of ``root`` that holds ``path`` (links followed), None when ``path`` is outside it."""
    try:
        relative = Path(os.path.realpath(path)).relative_to(os.path.realpath(root))
    except (OSError, ValueError):
        return None
    return relative.parts[0] if relative.parts else None


def prune_backups(backup_root: str, in_use: Iterable[str], keep: int) -> tuple[str, ...]:
    """Delete the backups ``plan_prune`` names under ``backup_root``; the names deleted.

    ``in_use`` are paths (the new backup, the Save's target); a backup folder that
    holds one is kept. A model backup is deleted only after all its device copies
    are. A failed delete is logged and skips the rest of that backup; the next Save
    tries again. Raises OSError only when ``backup_root`` cannot be listed.
    """
    root = Path(backup_root)
    folders = _real_folders(root)
    used = {name for name in (_top_level_name(root, path) for path in in_use if path) if name}
    deleted: list[str] = []
    failed: set[str] = set()
    for name in plan_prune(folders, keep, used, folders):
        model = _paired_model(name) or name
        if model in failed:
            continue
        try:
            delete_tree(root / name)
        except (DuckypadError, OSError) as e:
            console.info('prune_backups: %s', e)
            failed.add(model)
        else:
            deleted.append(name)
    return tuple(deleted)
