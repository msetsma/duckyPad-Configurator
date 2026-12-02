"""Import ``duckypad_config`` (and with it ``tk_gui``) with Tk, the network and dark-mode detection blocked, and report what import did.

Run as a script by ``test_gui_import.py`` (step 7.10), in a fresh process:

    python import_probe.py <output json>

Before the import, ``tkinter.Tk`` and ``tkinter.Tcl``, ``socket.socket``,
``socket.create_connection`` and ``socket.getaddrinfo``, and
``darkdetect.isDark`` are replaced by functions that record the attempt in
``ATTEMPTS`` and then raise. An import that opened a window, made a network
call or probed the dark mode fails, and so does one whose blocked call a
library caught: the report lists every attempt, and ``test_gui_import`` allows
only urllib3's local ``::1`` IPv6 probe.
Then the entry script's ``main()`` runs with ``tk_gui.start_gui`` replaced by a
stand-in, to record the version it passes and what the GUI does after the build.
"""

import json
import os
import socket
import sys
import tkinter
import traceback
from pathlib import Path
from types import SimpleNamespace


__all__ = ['main']

SRC = Path(__file__).resolve().parents[1] / 'src'


ATTEMPTS: list[dict[str, str]] = []


class BlockedAtImportError(RuntimeError):
    """Something import must not do (a window, a network call, a dark-mode probe) was attempted."""


def _refuse(what: str, args: tuple[object, ...], kwargs: dict[str, object]) -> BlockedAtImportError:
    """Record the attempt and its caller (the frame that called the blocked function), then return the error to raise."""
    caller = traceback.extract_stack()[-3]
    ATTEMPTS.append(
        {
            'what': what,
            'args': repr(args),
            'kwargs': repr(kwargs),
            'file': Path(caller.filename).as_posix(),
            'function': caller.name,
        }
    )
    return BlockedAtImportError(f'{what} called with {args!r} {kwargs!r}')


def _blocked(what: str) -> object:
    def call(*args: object, **kwargs: object) -> None:
        raise _refuse(what, args, kwargs)

    return call


class BlockedSocket(socket.socket):
    """``socket.socket`` stays a class (``ssl.SSLSocket`` subclasses it at import), but making one raises."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        raise _refuse('socket.socket', args, kwargs)


def _block() -> None:
    import darkdetect

    vars(tkinter)['Tk'] = _blocked('tkinter.Tk')
    vars(tkinter)['Tcl'] = _blocked('tkinter.Tcl')
    vars(socket)['socket'] = BlockedSocket
    for name in ('create_connection', 'getaddrinfo'):
        vars(socket)[name] = _blocked(f'socket.{name}')
    vars(darkdetect)['isDark'] = _blocked('darkdetect.isDark')


class RootStandIn:
    """Records what ``main`` asks of the root ``start_gui`` returned."""

    def __init__(self) -> None:
        self.calls: list[list[object]] = []

    def after(self, ms: int, func: object) -> None:
        self.calls.append(['after', ms, getattr(func, '__name__', repr(func))])

    def mainloop(self) -> None:
        self.calls.append(['mainloop'])


def _window_built(module: object) -> bool:
    from dpconfig.entrypoints.tk import ui_app

    try:
        _ = vars(module)['WINDOW'].app
    except ui_app.AppSlotError:
        return False
    return True


def _main_calls(entry: object, gui: object) -> list[list[object]]:
    root = RootStandIn()

    def start_gui(version: str) -> SimpleNamespace:
        root.calls.append(['start_gui', version])
        return SimpleNamespace(root=root)

    vars(gui)['start_gui'] = start_gui
    vars(entry)['main']()
    return root.calls


def main(argv: list[str]) -> int:
    """Import the GUI module with the blocks in place; write the report to ``argv[1]``."""
    sys.path.insert(0, str(SRC))
    _block()
    import certifi

    import duckypad_config
    from dpconfig.adapters import shared
    from dpconfig.entrypoints.tk import tk_gui

    report = {
        'default_root_is_none': getattr(tkinter, '_default_root', None) is None,
        'window_built': _window_built(tk_gui),
        'ssl_cert_file': os.environ.get('SSL_CERT_FILE'),
        'certifi_where': certifi.where(),
        'app_data_exists': Path(shared.app_save_path).exists(),
        'main_calls': _main_calls(duckypad_config, tk_gui),
        'version': duckypad_config.THIS_VERSION_NUMBER,
        'blocked_attempts': ATTEMPTS,
    }
    Path(argv[1]).write_text(json.dumps(report, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
