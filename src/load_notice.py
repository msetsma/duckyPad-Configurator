"""Dialog text for what a load left out on the card, without Tk (B4).

Save shows it once per load, before the first sync: the listed paths stay on
the device untouched, and the listed lines are not written back because Save
rewrites ``config.txt`` and ``profile_info.txt`` from the model.
"""

from load_report import LoadReport


__all__ = ['MAX_LISTED', 'NOTICE_TITLE', 'SkippedOnLoad', 'skipped_notice_text']

NOTICE_TITLE = 'Some files were not loaded'
# Entries listed per section before the rest is folded into a count.
MAX_LISTED = 12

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


class SkippedOnLoad:
    """The last load's report, and whether Save still owes the user its notice.

    The GUI keeps one of these. Each load replaces the report; the first Save
    after a load that skipped anything takes the notice text, later Saves get ''.
    Each finished sync releases the skipped files it wrote over (``synced``).
    """

    def __init__(self) -> None:
        self._report = LoadReport()
        self._notice_pending = False

    @property
    def report(self) -> LoadReport:
        """What the last load left out (empty before any load)."""
        return self._report

    def loaded(self, report: LoadReport) -> None:
        """Record a new load's ``report``; its notice is owed if it skipped anything."""
        self._report = report
        self._notice_pending = not report.is_empty

    def synced(self, model_root: str) -> None:
        """Record a finished sync from the model tree at ``model_root``.

        Skipped files the sync wrote over are no longer protected
        (``LoadReport.released_by``). Whether the notice is owed is unchanged.
        """
        self._report = self._report.released_by(model_root)

    def take_notice(self) -> str:
        """The notice text the first time after a load that skipped anything, else ''."""
        if not self._notice_pending:
            return ''
        self._notice_pending = False
        return skipped_notice_text(self._report)
