"""Open the backup folder in the OS's file browser (step 8.3: moved out of ``tk_gui``, behaviour unchanged). Tk-free."""

import shutil
import subprocess
from collections.abc import Callable


__all__ = ['open_backup_folder']


def _open_with(command: str, path: str) -> None:
    """Start the OS's opener on ``path``, without waiting; a missing ``command`` raises ``OSError``."""
    subprocess.Popen([shutil.which(command) or command, path])


def open_backup_folder(path: str, platform: str, open_url: Callable[[str], object]) -> None:
    """Show ``path``: ``open`` on macOS, ``xdg-open`` on Linux, ``open_url`` elsewhere."""
    if 'darwin' in platform:
        _open_with('open', path)
    elif 'linux' in platform:
        _open_with('xdg-open', path)
    else:
        open_url(path)
