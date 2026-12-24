"""Dialog text for what a load left out on the card (B4).

Save shows it once per load, before the first sync: the listed paths stay on
the device untouched, and the listed lines are not written back because Save
rewrites ``config.txt`` and ``profile_info.txt`` from the model.
"""

from collections.abc import Collection, Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import MappingProxyType

from dpconfig.adapters.load_report import LoadReport, follow
from dpconfig.adapters.stopped_save import ProtectedWrite, foreign_folders, is_written_over, protected_writes
from dpconfig.domain.profile_names import folder_key
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer.ui_ports import Buttons
from dpconfig.service_layer.worker import FileJob, run_here


__all__ = ['MAX_LISTED', 'NOTICE_BUTTONS', 'NOTICE_TITLE', 'SkippedOnLoad', 'skipped_notice_text']

NOTICE_TITLE = 'Some files were not loaded'
# Save shows the notice before it writes, and its one button goes on (D17).
NOTICE_BUTTONS = Buttons(yes='Continue saving')
MAX_LISTED = 12
_NO_RENAMES: Mapping[str, str] = MappingProxyType({})

_KEPT_HEADER = 'These files and folders on the duckyPad were not loaded. Save keeps them on the device untouched:'
_LOST_HEADER = (
    'These lines could not be read. Save rewrites config.txt and profile_info.txt, so they will not be written back:'
)
_BACKUP_NOTE = 'Backups made by Save hold only what was loaded.'


def _listed(entries: list[str], limit: int) -> list[str]:
    shown = [f'- {entry}' for entry in entries[:limit]]
    hidden = len(entries) - limit
    if hidden > 0:
        shown.append(f'...and {hidden} more')
    return shown


def skipped_notice_text(report: LoadReport, limit: int = MAX_LISTED) -> str:
    """The notice for ``report``: kept paths, then lost lines, each list cut at ``limit``.

    Empty when the report is empty (the GUI shows nothing then).
    """
    if report.is_empty:
        return ''
    sections: list[str] = []
    if report.skipped:
        kept = [f'{item.path} ({item.reason.value})' for item in report.skipped]
        sections.append('\n'.join([_KEPT_HEADER, *_listed(kept, limit)]))
    if report.lost_lines:
        lost = [f'{line.file} line {line.line_number}: {line.text}' for line in report.lost_lines]
        sections.append('\n'.join([_LOST_HEADER, *_listed(lost, limit)]))
    sections.append(_BACKUP_NOTE)
    return '\n\n'.join(sections)


def _written_paths(root_path: str, writes: tuple[ProtectedWrite, ...]) -> frozenset[str]:
    return frozenset(write.path for write in writes if is_written_over(root_path, write))


def _folder_keys(root_path: str) -> frozenset[str]:
    return frozenset(folder_key(entry.name) for entry in Path(root_path).iterdir())


class SkippedOnLoad:
    """The last load's report, and whether Save still owes the user its notice.

    The GUI keeps one of these. Each load replaces the report; the first Save
    after a load that skipped anything takes the notice text, later Saves get ''.
    Each finished sync releases the skipped files it wrote over or deleted
    (``synced``). Old key files the user chose to keep for a reassigned key
    (``stale_key_files``) are not asked about again until the next load
    (``keep``, ``kept``). After a sync that stopped, the next Save releases the
    skipped files it surely began to write over (``sync_started``, ``written_over``, B148).
    A folder a sync wrote a profile into is the app's from then on (``foreign_folders``, dpc-lrz).
    These four read files only inside the caller's ``file_job`` (B11); the fields change on the caller's thread.
    """

    def __init__(self) -> None:
        self._report = LoadReport()
        self._notice_pending = False
        self._kept: frozenset[str] = frozenset()
        self._writes: tuple[ProtectedWrite, ...] = ()
        self._own: frozenset[str] = frozenset()

    @property
    def report(self) -> LoadReport:
        """What the last load left out (empty before any load)."""
        return self._report

    def loaded(self, report: LoadReport) -> None:
        """Record a new load's ``report``; its notice is owed if it skipped anything."""
        self._report = report
        self._notice_pending = not report.is_empty
        self._kept = frozenset()
        self._writes = ()
        self._own = frozenset()

    @property
    def kept(self) -> frozenset[str]:
        """Old key files the user chose to keep since the last load; Save does not ask about them again."""
        return self._kept

    def keep(self, paths: Collection[str]) -> None:
        """Record that the user answered No to deleting ``paths`` (old key files of a reassigned key)."""
        self._kept = self._kept | frozenset(paths)

    def written_over(self, root_path: str, file_job: FileJob = run_here) -> frozenset[str]:
        """The skipped files that a stopped sync of the target at ``root_path`` wrote over (B148).

        Their old content is gone, so a Save may delete what is there. A file that sync may not have reached is
        not one of them. Changes nothing: a Save that is cancelled leaves it to the next one to look again.
        """
        return file_job(partial(_written_paths, root_path, self._writes))

    def foreign_folders(self, root_path: str, model_root: str, file_job: FileJob = run_here) -> tuple[str, ...]:
        """The folders at ``root_path`` that hold a profile the app never had and that a Save of ``model_root`` writes into."""
        unlisted = [name for name in self._report.unlisted_folders if folder_key(name) not in self._own]
        return file_job(partial(foreign_folders, root_path, model_root, unlisted)) if unlisted else ()

    def sync_started(self, plan: SyncPlan, written: Collection[str], file_job: FileJob = run_here) -> None:
        """Stop protecting ``written``, and remember which skipped files ``plan`` writes over, in case its sync stops."""
        kept = tuple(item for item in self._report.skipped if item.path not in written)
        self._report = replace(self._report, skipped=kept)
        self._writes = file_job(partial(protected_writes, plan, self._report.protected_paths))
        self._own |= file_job(partial(_folder_keys, plan.model_root))

    def synced(
        self,
        model_root: str,
        deleted: Collection[str] = (),
        renamed: Mapping[str, str] = _NO_RENAMES,
        file_job: FileJob = run_here,
    ) -> None:
        """Record a finished sync from the model tree at ``model_root`` that also deleted ``deleted``.

        Skipped files the sync wrote over (``LoadReport.released_by``) or
        deleted are no longer protected. The others follow the folders that the sync
        ``renamed`` (B118), and no other folder of a similar name. Whether the notice is owed is unchanged.
        """
        self._writes = ()
        released = file_job(partial(self._report.following(renamed).released_by, model_root))
        gone = frozenset(follow(path, renamed) for path in deleted)
        self._kept = frozenset(follow(path, renamed) for path in self._kept)
        self._report = replace(released, skipped=tuple(item for item in released.skipped if item.path not in gone))

    def pending_notice(self) -> str:
        """The notice text while it is owed (after a load that skipped anything, until taken), else ''."""
        return skipped_notice_text(self._report) if self._notice_pending else ''

    def take_notice(self) -> str:
        """The notice text the first time after a load that skipped anything, else ''."""
        notice = self.pending_notice()
        self._notice_pending = False
        return notice
