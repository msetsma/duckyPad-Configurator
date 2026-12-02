"""Open the app's web links in the browser (step L1b, from ``shared`` and ``ds_stdlib``).

On Linux as root the browser is not started: the URL is printed to the console
and a Tk dialog says so. B70: that dialog's errors are narrowed to
``ImportError``, ``TclError`` and ``RuntimeError``; any other error propagates.
"""

import os
import sys
import webbrowser

from dpconfig.adapters.console_log import console


__all__ = [
    'RESOURCE_LINKS',
    'ROOT_BROWSER_NOTICE',
    'app_update_click',
    'open_discord_link',
    'open_dpp_page',
    'open_duckypad_troubleshooting_url',
    'open_duckypad_user_manual_url',
    'open_mac_linux_instruction',
    'open_profile_autoswitcher_url',
    'open_stdlib_doc_url',
    'open_tindie_store',
    'open_url_safe',
    'script_instruction_click',
    'stdlib_readme_url',
]

ROOT_BROWSER_NOTICE = 'Cannot open webbrowser as root.\n\nPlease click the link printed in your terminal manually.'
stdlib_readme_url = 'https://github.com/duckyPad/DPDS-Standard-Library/blob/master/README.md'


def _is_linux_root() -> bool:
    if sys.platform == 'win32':
        return False
    return 'linux' in sys.platform.lower() and os.geteuid() == 0


def _show_root_notice() -> None:
    try:
        from tkinter import TclError, messagebox
    except ImportError as e:
        console.info('%s', e)
        return
    try:
        messagebox.showinfo(title='Info', message=ROOT_BROWSER_NOTICE)
    except (TclError, RuntimeError) as e:
        console.info('%s', e)


def open_url_safe(url: str) -> None:
    """Open ``url`` in the browser; as root on Linux, print it and show a dialog instead."""
    if _is_linux_root():
        console.info('%s', f'\nOpen this URL manually ------>   {url}\n')
        _show_root_notice()
        return
    webbrowser.open(url)


def open_discord_link() -> None:
    """Open the duckyPad Discord invite."""
    open_url_safe('https://discord.gg/4sJCBx5')


def app_update_click(event: object) -> None:
    """Open the latest Configurator release (bound to the update label)."""
    open_url_safe('https://github.com/duckyPad/duckyPad-Configurator/releases/latest')


def open_profile_autoswitcher_url() -> None:
    """Open the profile autoswitcher README."""
    open_url_safe('https://github.com/duckyPad/duckyPad-profile-autoswitcher/blob/master/README.md')


def open_tindie_store() -> None:
    """Open the store links page."""
    open_url_safe('https://dekunukem.github.io/duckyPad-Pro/doc/store_links.html')


def open_mac_linux_instruction() -> None:
    """Open the macOS / Linux notes."""
    open_url_safe('https://dekunukem.github.io/duckyPad-Pro/doc/linux_macos_notes.html')


def script_instruction_click(event: object) -> None:
    """Open the duckyScript documentation (bound to the script instruction label)."""
    open_url_safe('https://dekunukem.github.io/duckyPad-Pro/doc/duckyscript_info.html')


def open_dpp_page(event: object) -> None:
    """Open the duckyPad Pro README."""
    open_url_safe('https://dekunukem.github.io/duckyPad-Pro/README.html')


def open_duckypad_user_manual_url() -> None:
    """Open the getting-started guide."""
    open_url_safe('https://dekunukem.github.io/duckyPad-Pro/doc/getting_started.html')


def open_duckypad_troubleshooting_url() -> None:
    """Open the troubleshooting guide."""
    open_url_safe('https://dekunukem.github.io/duckyPad-Pro/doc/troubleshooting.html')


def open_stdlib_doc_url() -> None:
    """Open the stdlib README (the header editor's StdLib Docs button)."""
    open_url_safe(stdlib_readme_url)


# What each of the footer's resource buttons opens (``ui_layout`` names them).
RESOURCE_LINKS = {
    'user_manual': open_duckypad_user_manual_url,
    'autoswitcher': open_profile_autoswitcher_url,
    'discord': open_discord_link,
    'troubleshooting': open_duckypad_troubleshooting_url,
    'tindie': open_tindie_store,
}
