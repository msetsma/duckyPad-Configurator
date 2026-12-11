"""The ports of a run without a window (F13 ``push``): dialogs that answer from a flag, a status line on the console.

Every message a flow shows goes to the console with its title. The questions:

- ``askyesno_warning`` asks before data goes away (B4 profile deletes, B4 stale key files,
  B69 dropped keys, B142 unsaved changes). ``--yes`` answers Yes. Without it the answer is a
  refusal: No, or for a question whose No still goes on writing (``stale_key_files.STALE_TITLE``)
  ``ChoiceUnansweredError``, which cancels Save before any device write (D17).
- ``askyesno`` (Connect's model questions and the macOS and Linux scan fallback, where No loads a
  folder) raises ``ChoiceUnansweredError``: a push never guesses a model or falls back to a folder.
- ``askokcancel`` (the firmware gate's update page, Connect's "not found" and failed-scan
  fallbacks) answers Cancel; the firmware gate refuses a firmware outside the window either way.
- The pickers answer '' (cancelled).
"""

from dataclasses import dataclass, field

from dpconfig.adapters.console_log import console
from dpconfig.service_layer import stale_key_files
from dpconfig.service_layer.ui_ports import Buttons, ChoiceUnansweredError
from dpconfig.service_layer.update_label import UpdateLabel


__all__ = ['NO_GOES_ON_TITLES', 'ConsoleLabel', 'ConsoleStatus', 'HeadlessDialogs', 'HeadlessGrid']

# Questions whose No keeps writing: refusing one must stop Save instead (D17).
NO_GOES_ON_TITLES = frozenset({stale_key_files.STALE_TITLE})


def _one_line(text: str | None) -> str:
    return ' '.join((text or '').split())


@dataclass(frozen=True)
class HeadlessDialogs:
    """``ui_ports.SaveDialogs`` for a run without a window; ``refused`` and ``errors`` collect what stopped it."""

    yes: bool
    refused: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def askyesno_warning(self, title: str, message: str, *, buttons: Buttons | None = None) -> bool:
        del buttons  # --yes answers, not a button
        console.warning('%s: %s', title, _one_line(message))
        if self.yes:
            console.info('  --yes: answered Yes')
            return True
        self.refused.append(title)
        console.warning('  refused: run again with --yes to accept')
        if title in NO_GOES_ON_TITLES:
            raise ChoiceUnansweredError(title)
        return False

    def askyesno(self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None) -> bool:
        del buttons
        console.warning('%s: %s', title or 'Question', _one_line(message))
        self.refused.append(title or _one_line(message))
        raise ChoiceUnansweredError(_one_line(message))

    def askokcancel(
        self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None
    ) -> bool:
        del buttons
        console.warning('%s: %s', title or 'Question', _one_line(message))
        console.info('  answered Cancel')
        return False

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        console.info('%s: %s', title or 'Info', _one_line(message))

    def showwarning(
        self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None
    ) -> None:
        del buttons
        console.warning('%s: %s', title or 'Warning', _one_line(message))

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        self.errors.append(_one_line(message))
        console.error('%s: %s', title or 'Error', _one_line(message))

    def askdirectory(self) -> str:
        return ''

    def askopenfilename(self, title: str) -> str:
        del title
        return ''


class ConsoleStatus:
    """``ui_ports.StatusLine`` on the console: each new text is one line; ``history`` keeps them in order."""

    def __init__(self) -> None:
        self.history: list[str] = []

    def set(self, text: str, /) -> None:
        self.history.append(text)
        if text:
            console.info('%s', text)

    def get(self) -> str:
        return self.history[-1] if self.history else ''

    def progress(self, text: str) -> None:
        """A ``ProgressCallback`` (the SD dump, the sync, the drive wait)."""
        console.info('  %s', text)


class HeadlessGrid:
    """``ui_ports.GridView`` with no widgets; ``editable`` is whether the last load ended well (Save allowed)."""

    def __init__(self) -> None:
        self.editable = False

    def ui_reset(self) -> None:
        self.editable = False

    def update_profile_display(self) -> None:
        """Nothing to redraw."""

    def enable_buttons(self) -> None:
        self.editable = True

    def show_relf(self) -> None:
        """No encoder panel to show."""

    def hide_relf(self) -> None:
        """No encoder panel to hide."""

    def select_first_profile(self) -> None:
        """No profile list."""


class ConsoleLabel:
    """``ui_ports.UpdateLabelView`` for the firmware label: the text goes to the console; no click."""

    def show(self, style: UpdateLabel) -> None:
        console.info('firmware: %s', style.text)
