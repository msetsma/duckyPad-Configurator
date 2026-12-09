"""``tools/release/screen_png.py``: the PNG reader of the app smoke test."""

import random
import struct

import pytest
from screen_png import PngError, read_png

from release.screens import PngSpec, png


WIDTH, HEIGHT = 7, 5
RGB = bytes(random.Random(1).randrange(256) for _ in range(WIDTH * HEIGHT * 3))


def test_rgb_in_every_filter_round_trips() -> None:
    shot = read_png(png(WIDTH, RGB, PngSpec(filters=(0, 1, 2, 3, 4))))
    assert (shot.width, shot.height, shot.rgb) == (WIDTH, HEIGHT, RGB)


def test_rgba_drops_the_alpha() -> None:
    rgba = b''.join(RGB[i : i + 3] + b'\x80' for i in range(0, len(RGB), 3))
    assert read_png(png(WIDTH, rgba, PngSpec(colour_type=6, filters=(4, 3)))).rgb == RGB


def test_grey_and_grey_alpha_become_rgb() -> None:
    grey = RGB[: WIDTH * HEIGHT]
    expected = b''.join(bytes((g, g, g)) for g in grey)
    assert read_png(png(WIDTH, grey, PngSpec(colour_type=0, filters=(1, 2)))).rgb == expected
    grey_alpha = b''.join(bytes((g, 255)) for g in grey)
    assert read_png(png(WIDTH, grey_alpha, PngSpec(colour_type=4, filters=(4,)))).rgb == expected


def test_palette_looks_up_each_index() -> None:
    palette = bytes((10, 20, 30, 40, 50, 60, 70, 80, 90))
    indices = bytes(i % 3 for i in range(WIDTH * HEIGHT))
    expected = b''.join(palette[i * 3 : i * 3 + 3] for i in indices)
    assert read_png(png(WIDTH, indices, PngSpec(colour_type=3, palette=palette))).rgb == expected


def test_row_returns_one_row() -> None:
    shot = read_png(png(WIDTH, RGB, PngSpec()))
    assert shot.row(2) == RGB[2 * WIDTH * 3 : 3 * WIDTH * 3]


@pytest.mark.parametrize(
    ('spec', 'match'),
    [
        (PngSpec(depth=16), 'bit depth 16'),
        (PngSpec(interlace=1), 'interlace 1'),
        (PngSpec(colour_type=3), 'without a PLTE'),
    ],
)
def test_unsupported_pngs_are_refused(spec: PngSpec, match: str) -> None:
    samples = RGB if spec.colour_type == 2 else RGB[: WIDTH * HEIGHT]
    with pytest.raises(PngError, match=match):
        read_png(png(WIDTH, samples, spec))


def test_a_file_that_is_not_a_png_is_refused() -> None:
    with pytest.raises(PngError, match='not a PNG'):
        read_png(b'BM' + bytes(100))


def test_broken_data_is_refused() -> None:
    data = bytearray(png(WIDTH, RGB, PngSpec()))
    at = data.index(b'IDAT') + 4
    data[at : at + 4] = b'\xff\xff\xff\xff'
    with pytest.raises(PngError, match='does not decompress'):
        read_png(bytes(data))


def test_short_data_is_refused() -> None:
    data = png(WIDTH, RGB[: -WIDTH * 3], PngSpec())
    header_at = data.index(b'IHDR') + 4
    tall = data[:header_at] + struct.pack('>II', WIDTH, HEIGHT) + data[header_at + 8 :]
    with pytest.raises(PngError, match='expected'):
        read_png(tall)
