"""Read a screenshot PNG into packed RGB bytes, with the standard library only.

The app smoke test (``app_smoke.py``) reads the screenshots that the OS tools write: PowerShell's
System.Drawing on Windows, ``screencapture`` on macOS and ImageMagick's ``import`` on Linux. All of them
write 8-bit, non-interlaced PNGs; this reader takes every colour type of that kind and drops the alpha
channel, since a screenshot is opaque.
"""

import struct
import zlib
from dataclasses import dataclass


__all__ = ['PngError', 'Screenshot', 'read_png']

SIGNATURE = b'\x89PNG\r\n\x1a\n'
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}  # colour type: samples per pixel
RGB = 3
MOD_256 = bytes(i & 0xFF for i in range(512))


class PngError(ValueError):
    """The file is not a PNG this reader takes."""


@dataclass(frozen=True)
class Screenshot:
    """An opaque image: ``rgb`` holds ``width * height`` pixels, 3 bytes each, row by row from the top."""

    width: int
    height: int
    rgb: bytes

    def row(self, y: int) -> bytes:
        """Return row ``y`` as packed RGB bytes."""
        start = y * self.width * RGB
        return self.rgb[start : start + self.width * RGB]


@dataclass(frozen=True)
class _Header:
    width: int
    height: int
    colour_type: int


def _chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if not data.startswith(SIGNATURE):
        message = 'not a PNG file'
        raise PngError(message)
    chunks = []
    at = len(SIGNATURE)
    while at + 8 <= len(data):
        length, kind = struct.unpack('>I4s', data[at : at + 8])
        chunks.append((kind, data[at + 8 : at + 8 + length]))
        at += 12 + length
        if kind == b'IEND':
            break
    return chunks


def _header(body: bytes) -> _Header:
    width, height, depth, colour_type, _compression, _filter, interlace = struct.unpack('>IIBBBBB', body)
    if depth != 8 or colour_type not in CHANNELS or interlace:
        message = f'unsupported PNG: bit depth {depth}, colour type {colour_type}, interlace {interlace}'
        raise PngError(message)
    return _Header(width, height, colour_type)


def _paeth(left: int, up: int, corner: int) -> int:
    guess = left + up - corner
    to_left, to_up, to_corner = abs(guess - left), abs(guess - up), abs(guess - corner)
    if to_left <= to_up and to_left <= to_corner:
        return left
    return up if to_up <= to_corner else corner


def _unfilter_row(kind: int, line: bytes, prev: bytes, bpp: int) -> bytes:
    if kind == 0:
        return line
    if kind == 2:  # Up: no dependency inside the row, so it runs at C speed.
        return bytes(map(MOD_256.__getitem__, map(int.__add__, line, prev)))
    row = bytearray(line)
    for i in range(len(row)):
        left = row[i - bpp] if i >= bpp else 0
        if kind == 1:
            row[i] = (row[i] + left) & 0xFF
        elif kind == 3:
            row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif kind == 4:
            corner = prev[i - bpp] if i >= bpp else 0
            row[i] = (row[i] + _paeth(left, prev[i], corner)) & 0xFF
        else:
            message = f'unknown PNG filter {kind}'
            raise PngError(message)
    return bytes(row)


def _samples(header: _Header, compressed: bytes) -> bytes:
    bpp = CHANNELS[header.colour_type]
    stride = header.width * bpp
    raw = zlib.decompress(compressed)
    if len(raw) != header.height * (stride + 1):
        message = f'PNG data has {len(raw)} bytes, expected {header.height * (stride + 1)}'
        raise PngError(message)
    rows = []
    prev = bytes(stride)
    for y in range(header.height):
        at = y * (stride + 1)
        prev = _unfilter_row(raw[at], raw[at + 1 : at + 1 + stride], prev, bpp)
        rows.append(prev)
    return b''.join(rows)


def _to_rgb(header: _Header, samples: bytes, palette: bytes) -> bytes:
    kind = header.colour_type
    if kind == 2:
        return samples
    rgb = bytearray(header.width * header.height * RGB)
    if kind == 6:
        for c in range(RGB):
            rgb[c::RGB] = samples[c::4]
    elif kind == 3:
        if not palette:
            message = 'palette PNG without a PLTE chunk'
            raise PngError(message)
        table = palette.ljust(256 * RGB, b'\0')
        for c in range(RGB):
            rgb[c::RGB] = samples.translate(table[c::RGB])
    else:  # grey (0) or grey with alpha (4)
        grey = samples[:: CHANNELS[kind]]
        for c in range(RGB):
            rgb[c::RGB] = grey
    return bytes(rgb)


def read_png(data: bytes) -> Screenshot:
    """Decode ``data``; raises ``PngError`` for a file that is not an 8-bit, non-interlaced PNG."""
    chunks = _chunks(data)
    if not chunks or chunks[0][0] != b'IHDR':
        message = 'PNG without an IHDR chunk first'
        raise PngError(message)
    header = _header(chunks[0][1])
    compressed = b''.join(body for kind, body in chunks if kind == b'IDAT')
    palette = b''.join(body for kind, body in chunks if kind == b'PLTE')
    try:
        samples = _samples(header, compressed)
    except zlib.error as error:
        message = f'PNG data does not decompress: {error}'
        raise PngError(message) from error
    return Screenshot(header.width, header.height, _to_rgb(header, samples, palette))
