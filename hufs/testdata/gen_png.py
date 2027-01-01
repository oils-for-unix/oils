#!/usr/bin/env python3
"""gen_png.py: Write a PNG that says "Oils", using only the Python stdlib.

(Written by Claude.)

Usage:
    gen_png.py OUT_PNG SCALE [NOISE]

SCALE is the size of each font pixel.  NOISE > 0 adds random speckles, which
PNG can't compress, so the file is big.  It's seeded, so the output is the same
every time.

Works with Python 2 and 3.
"""
from __future__ import print_function

import random
import struct
import sys
import zlib

# A 5x7 bitmap font, with just the letters we need
GLYPHS = {
    'O': [
        '.###.',
        '#...#',
        '#...#',
        '#...#',
        '#...#',
        '#...#',
        '.###.',
    ],
    'i': [
        '..#..',
        '.....',
        '.##..',
        '..#..',
        '..#..',
        '..#..',
        '.###.',
    ],
    'l': [
        '.##..',
        '..#..',
        '..#..',
        '..#..',
        '..#..',
        '..#..',
        '.###.',
    ],
    's': [
        '.....',
        '.....',
        '.####',
        '#....',
        '.###.',
        '....#',
        '####.',
    ],
}

# One color for each letter: orange, pink, yellow, green
LETTER_COLORS = [(255, 140, 0), (255, 105, 180), (255, 215, 0), (50, 205, 50)]
SHADOW = (30, 20, 60)

# The background is a diagonal gradient between these
BG_START = (70, 30, 120)  # purple
BG_END = (0, 160, 170)  # teal


def _Mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def Pixels(text, scale, noise):
    """Return (width, height, rows), where each row is a list of (r, g, b)."""
    gap = 1  # font pixels between letters
    margin = 2
    cols = margin * 2 + len(text) * 5 + (len(text) - 1) * gap
    lines = margin * 2 + 7
    width = cols * scale
    height = lines * scale

    # Which font pixels are on, and in which color
    on = {}  # (x, y) -> color
    for i, ch in enumerate(text):
        x0 = margin + i * (5 + gap)
        color = LETTER_COLORS[i % len(LETTER_COLORS)]
        for y, row in enumerate(GLYPHS[ch]):
            for x, cell in enumerate(row):
                if cell == '#':
                    on[(x0 + x, margin + y)] = color

    rand = random.Random(42)
    shadow = max(1, scale // 4)
    rows = []
    for py in range(height):
        row = []
        for px in range(width):
            fx, fy = px // scale, py // scale
            sx, sy = (px - shadow) // scale, (py - shadow) // scale
            if (fx, fy) in on:
                c = on[(fx, fy)]
            elif (sx, sy) in on:
                c = SHADOW
            else:
                c = _Mix(BG_START, BG_END, float(px + py) / (width + height))
            if noise:
                c = tuple(
                    min(255, max(0, v + rand.randint(-noise, noise)))
                    for v in c)
            row.append(c)
        rows.append(row)
    return width, height, rows


def _Chunk(kind, data):
    body = kind + data
    crc = zlib.crc32(body) & 0xffffffff
    return struct.pack('>I', len(data)) + body + struct.pack('>I', crc)


def EncodePng(width, height, rows):
    """8-bit RGB, no interlacing, filter type 0 on every row."""
    raw = bytearray()
    for row in rows:
        raw.append(0)  # filter type: None
        for r, g, b in row:
            raw.extend((r, g, b))

    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    return b''.join([
        b'\x89PNG\r\n\x1a\n',
        _Chunk(b'IHDR', ihdr),
        _Chunk(b'IDAT', zlib.compress(bytes(raw), 9)),
        _Chunk(b'IEND', b''),
    ])


def main(argv):
    out_path = argv[1]
    scale = int(argv[2])
    noise = int(argv[3]) if len(argv) > 3 else 0

    width, height, rows = Pixels('Oils', scale, noise)
    png = EncodePng(width, height, rows)
    with open(out_path, 'wb') as f:
        f.write(png)
    print('Wrote %s: %d x %d, %d bytes' % (out_path, width, height, len(png)),
          file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv)
