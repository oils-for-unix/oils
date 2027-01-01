#!/usr/bin/env python3
"""gen_png.py: Write a big PNG of a circle, using only the Python stdlib.

(Written by Claude.)

Usage:
    gen_png.py OUT_PNG
"""
from __future__ import print_function

import struct
import sys
import zlib


def main(argv):
    out_path = argv[1]

    size = 1000  # width and height in pixels
    background = b'\x46\x1e\x78'  # purple, as RGB bytes
    circle = b'\xff\x8c\x00'  # orange

    # Each row of pixels starts with a filter type byte, 0 for none
    center = size / 2.0
    radius = size * 0.4
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            inside = (x - center)**2 + (y - center)**2 < radius**2
            raw.extend(circle if inside else background)

    # A PNG file is a signature, then chunks of: length, type, data, CRC
    def Chunk(kind, data):
        crc = zlib.crc32(kind + data) & 0xffffffff
        return struct.pack('>I', len(data)) + kind + data + struct.pack(
            '>I', crc)

    # IHDR: width, height, 8 bits per channel, color type 2 (RGB), then
    # compression, filter, and interlace methods, all 0
    header = struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0)

    # Compression level 0, so the file is big: about 3 bytes per pixel
    png = (b'\x89PNG\r\n\x1a\n' + Chunk(b'IHDR', header) +
           Chunk(b'IDAT', zlib.compress(bytes(raw), 0)) + Chunk(b'IEND', b''))

    with open(out_path, 'wb') as f:
        f.write(png)
    print('Wrote %s: %d bytes' % (out_path, len(png)), file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv)
