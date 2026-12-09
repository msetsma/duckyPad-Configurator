"""Synthetic screenshots for the app smoke test: a PNG writer and a painter of layout B.

``main_screen`` reads real screenshots in CI; these draw the same shapes (bars, stage, card, buttons, status dot)
in the theme colours, so each test can break one thing and see the check name it.
"""

import struct
import zlib
from dataclasses import dataclass, field

from main_screen import LIGHT, Theme
from screen_png import Screenshot


Colour = tuple[int, int, int]

DESKTOP = (30, 60, 90)
BORDER = {'light': (0x8E, 0x8C, 0x86), 'dark': (0x74, 0x74, 0x7D)}
MUTED = {'light': (0x62, 0x61, 0x5D), 'dark': (0xA8, 0xA8, 0xA4)}


def paeth(left: int, up: int, corner: int) -> int:
    guess = left + up - corner
    to_left, to_up, to_corner = abs(guess - left), abs(guess - up), abs(guess - corner)
    if to_left <= to_up and to_left <= to_corner:
        return left
    return up if to_up <= to_corner else corner


def _filter(kind: int, row: bytes, prev: bytes, bpp: int) -> bytes:
    out = bytearray(len(row))
    for i, value in enumerate(row):
        left = row[i - bpp] if i >= bpp else 0
        corner = prev[i - bpp] if i >= bpp else 0
        base = (0, left, prev[i], (left + prev[i]) >> 1, paeth(left, prev[i], corner))[kind]
        out[i] = (value - base) & 0xFF
    return bytes([kind]) + bytes(out)


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))


@dataclass(frozen=True)
class PngSpec:
    """How to write a PNG: colour type, the filter of each row (cycled), bit depth and interlace."""

    colour_type: int = 2
    filters: tuple[int, ...] = (0,)
    depth: int = 8
    interlace: int = 0
    palette: bytes = b''


def png(width: int, samples: bytes, spec: PngSpec) -> bytes:
    """Encode ``samples`` (rows of ``width`` pixels in the colour type's layout) as a PNG file."""
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[spec.colour_type]
    stride = width * bpp
    height = len(samples) // stride
    rows = []
    prev = bytes(stride)
    for y in range(height):
        row = samples[y * stride : (y + 1) * stride]
        rows.append(_filter(spec.filters[y % len(spec.filters)], row, prev, bpp))
        prev = row
    header = struct.pack('>IIBBBBB', width, height, spec.depth, spec.colour_type, 0, 0, spec.interlace)
    chunks = [_chunk(b'IHDR', header)]
    if spec.palette:
        chunks.append(_chunk(b'PLTE', spec.palette))
    chunks += [_chunk(b'IDAT', zlib.compress(b''.join(rows))), _chunk(b'IEND', b'')]
    return b'\x89PNG\r\n\x1a\n' + b''.join(chunks)


@dataclass  # gate: mutable: a canvas is painted in place, rectangle by rectangle
class Canvas:
    """A screen to paint on, filled with the desktop colour."""

    width: int
    height: int
    pixels: bytearray = field(default_factory=bytearray)

    def __post_init__(self) -> None:
        self.pixels = bytearray(bytes(DESKTOP) * (self.width * self.height))

    def rect(self, x: int, y: int, size: tuple[int, int], colour: Colour) -> None:
        w, h = size
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, self.width), min(y + h, self.height)
        for row in range(y0, y1):
            at = (row * self.width + x0) * 3
            self.pixels[at : at + (x1 - x0) * 3] = bytes(colour) * (x1 - x0)

    def shot(self) -> Screenshot:
        return Screenshot(self.width, self.height, bytes(self.pixels))

    def png(self) -> bytes:
        return png(self.width, bytes(self.pixels), PngSpec())


@dataclass(frozen=True)
class Look:
    """What the painted app shows: its theme, scale and which parts are present or broken."""

    theme: Theme = LIGHT
    scale: float = 1.0
    origin: tuple[int, int] = (60, 50)
    window: tuple[int, int] = (1280, 860)
    disabled: tuple[bool, bool, bool] = (False, False, True)  # Open folder, Connect, Save
    card: bool = True
    error_dot: bool = False
    error_card: bool = False
    overlay: Colour | None = None


def paint(look: Look, screen: tuple[int, int] = (1400, 1000)) -> Canvas:
    """Paint layout B as a freshly started app draws it, changed by ``look``."""
    canvas = Canvas(*screen)
    s = look.scale
    t = look.theme
    x0, y0 = look.origin
    w, h = round(look.window[0] * s), round(look.window[1] * s)
    top, bottom = round(52 * s), round(52 * s)
    canvas.rect(x0, y0, (w, top), t.surface)
    canvas.rect(x0, y0 + top, (w, 1), (0xE1, 0xDF, 0xDA))
    stage_y, stage_h = y0 + top + 1, h - top - bottom - 2
    canvas.rect(x0, stage_y, (w, stage_h), look.overlay or t.bg)
    canvas.rect(x0, stage_y + stage_h, (w, 1), (0xE1, 0xDF, 0xDA))
    bar_y = stage_y + stage_h + 1
    canvas.rect(x0, bar_y, (w, bottom), t.surface)
    if look.card:
        cw, ch = round(340 * s), round(110 * s)
        canvas.rect(x0 + (w - cw) // 2, stage_y + (stage_h - ch) // 2, (cw, ch), t.surface)
    dot = t.err if look.error_dot else MUTED[t.name]
    canvas.rect(x0 + round(16 * s), bar_y + round(20 * s), (round(9 * s), round(9 * s)), dot)
    _buttons(canvas, look, x0 + w, bar_y)
    if look.error_card:
        canvas.rect(x0 + w - round(456 * s), y0 + round(60 * s), (round(440 * s), round(80 * s)), t.err_bg)
    return canvas


def _buttons(canvas: Canvas, look: Look, right: int, bar_y: int) -> None:
    s = look.scale
    x = right - round(16 * s)
    for width, disabled in zip((60, 80, 95), reversed(look.disabled), strict=True):
        bw, bh = round(width * s), round(31 * s)
        x -= bw
        edge = (0xE1, 0xDF, 0xDA) if disabled else BORDER[look.theme.name]
        canvas.rect(x, bar_y + round(10 * s), (bw, bh), edge)
        fill = look.theme.disabled_bg if disabled else look.theme.surface
        canvas.rect(x + 1, bar_y + round(10 * s) + 1, (bw - 2, bh - 2), fill)
        x -= round(8 * s)
