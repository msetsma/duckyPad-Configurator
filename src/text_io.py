"""Read and write the text files of a profile tree, without Tk (B54).

Every text file the app writes (``profile_info.txt``, ``user_header.txt``,
``config.txt``, ``key<N>.txt``, the stdlib cache) is UTF-8 with LF line
endings, the same bytes on every OS. Reads decode UTF-8 and fall back to the
encoding older builds wrote with on Windows, so files saved by those builds
still load. Line endings are read as universal newlines (``\\r\\n`` and ``\\r``
become ``\\n``), like ``open()`` in text mode.
"""

import codecs
import io
import locale
from pathlib import Path
from typing import IO


__all__ = ['TEXT_ENCODING', 'legacy_encoding', 'open_text_reader', 'open_text_writer', 'read_text', 'write_text']

TEXT_ENCODING = 'utf-8'
# What older builds wrote on a Windows machine whose locale encoding is UTF-8 is
# still UTF-8, so the usual Windows ANSI code page is the next best guess.
_LEGACY_FALLBACK = 'cp1252'


def legacy_encoding() -> str:
    """Encoding tried when a file is not valid UTF-8.

    Older builds wrote ``profile_info.txt`` and ``user_header.txt`` with the
    locale encoding: this machine's, unless that is UTF-8 too, then cp1252.
    """
    preferred = locale.getpreferredencoding(do_setlocale=False)
    if codecs.lookup(preferred).name == codecs.lookup(TEXT_ENCODING).name:
        return _LEGACY_FALLBACK
    return preferred


def _decode(data: bytes) -> str:
    try:
        return data.decode(TEXT_ENCODING)
    except UnicodeDecodeError:
        # Raises UnicodeDecodeError (a ValueError) when the legacy codec fails too.
        return data.decode(legacy_encoding())


def read_text(path: str | Path) -> str:
    """The whole file as text, line endings folded to ``\\n``."""
    return io.StringIO(_decode(Path(path).read_bytes()), newline=None).getvalue()


def open_text_reader(path: str | Path) -> io.StringIO:
    """The decoded file as a stream; iterating it yields lines ending in ``\\n``, like ``open()``."""
    return io.StringIO(read_text(path))


def open_text_writer(path: str | Path) -> IO[str]:
    """Open ``path`` for writing UTF-8 text with every ``\\n`` written as-is (no CRLF)."""
    return Path(path).open('w', encoding=TEXT_ENCODING, newline='')


def write_text(path: str | Path, text: str) -> None:
    """Write ``text`` to ``path`` as UTF-8, ``\\n`` kept as-is on every OS."""
    with open_text_writer(path) as f:
        f.write(text)
