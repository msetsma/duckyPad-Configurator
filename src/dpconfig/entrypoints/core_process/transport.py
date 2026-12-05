"""JSON lines over stdio for the core process: stdout is the protocol's alone, stdin end of file means the UI is gone.

``claim_stdout`` must run before anything else writes to stdout. It keeps a
duplicate of fd 1 for the protocol and points fd 1 itself at stderr, so
``print``, ``console_log`` (which writes to ``sys.stdout``), ``os.write(1, ...)``
and C libraries all land in stderr and never corrupt the message stream.
Swapping ``sys.stdout`` alone would miss the last two.
"""

import json
import os
import sys
import threading
from collections.abc import Callable, Iterator
from typing import BinaryIO, Protocol

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.core_process.protocol import Record


__all__ = ['LineWriter', 'OutStream', 'claim_stdout', 'read_lines']


def claim_stdout() -> BinaryIO:
    """The protocol's stream (the real stdout); from now on fd 1 and ``sys.stdout`` write to stderr."""
    sys.stdout.flush()
    proto_fd = os.dup(1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return os.fdopen(proto_fd, 'wb')


class OutStream(Protocol):
    """Where ``LineWriter`` writes: the claimed stdout, or a test's fake peer."""

    def write(self, data: bytes, /) -> object: ...

    def flush(self) -> object: ...


class LineWriter:
    """Writes one record per line, from any thread; a dead peer never raises into the caller.

    ``alive`` turns False at the first failed write. Later writes are dropped: the
    UI is gone, and end of file on stdin ends the process once the flow thread is done.
    The hooks given to ``when_gone`` run once then, on the thread whose write failed.
    """

    def __init__(self, stream: OutStream) -> None:
        self._stream = stream
        self._lock = threading.Lock()
        self._gone_hooks: list[Callable[[], object]] = []
        self.alive = True

    def when_gone(self, hook: Callable[[], object]) -> None:
        """Call ``hook`` at the first failed write; at once when one has failed already."""
        with self._lock:
            if self.alive:
                self._gone_hooks.append(hook)
                return
        hook()

    def send(self, message: Record) -> None:
        """Write ``message`` as one line of ASCII JSON.

        ``ensure_ascii`` escapes every character that is not ASCII, a lone surrogate
        included: a path that Python decoded with ``surrogateescape`` (a file name
        that is not UTF-8 on Linux) goes out as ``\\udcxx`` and comes back from a JS
        string unchanged, where ``model_dump_json`` would raise.
        """
        text = json.dumps(message.model_dump(mode='json'), ensure_ascii=True, separators=(',', ':'))
        line = text.encode('ascii') + b'\n'
        with self._lock:
            if not self.alive:
                return
            try:
                self._stream.write(line)
                self._stream.flush()
            except (OSError, ValueError):  # ValueError: the stream is closed
                self.alive = False
                hooks, self._gone_hooks = self._gone_hooks, []
            else:
                return
        console.info('send failed: the UI is gone')
        for hook in hooks:  # outside the lock: a hook may write, or take locks of its own
            hook()


def read_lines(stream: BinaryIO) -> Iterator[bytes]:
    """The non-blank lines of ``stream`` until end of file or a read error, either of which means the UI is gone."""
    while True:
        try:
            line = stream.readline()
        except OSError:
            return
        if not line:
            return
        if line.strip():
            yield line
