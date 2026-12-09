"""F16: a fixture that runs ``log_setup.configure`` in this process and puts the logging config back afterwards."""

import logging
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.common import log_setup


__all__ = ['Configure', 'configured_logging']

Configure = Callable[..., log_setup.OperationTag]


@pytest.fixture
def configured_logging(tmp_path: Path) -> Iterator[Configure]:
    """``configure(entry, env)`` logs to ``tmp_path / 'logs'``; the root, app and console loggers are restored after."""
    root = logging.getLogger()
    saved_root = (list(root.handlers), root.level)
    saved_apps = {name: logging.getLogger(name).level for name in log_setup.APP_LOGGERS}
    saved_console = (list(console.handlers), console.propagate)

    def configure(entry: log_setup.Entry, env: dict[str, str] | None = None) -> log_setup.OperationTag:
        return log_setup.configure(entry, env or {}, tmp_path / 'logs')

    yield configure
    for handler in root.handlers:
        if handler not in saved_root[0]:
            handler.close()
    root.handlers[:] = saved_root[0]
    root.setLevel(saved_root[1])
    for name, level in saved_apps.items():
        logging.getLogger(name).setLevel(level)
    console.handlers[:] = saved_console[0]
    console.propagate = saved_console[1]
