#!/usr/bin/env python2
"""data_lang/utf8.py - UTF-8 functions shared by OSH, YSH, J8, and HTM8"""
from __future__ import print_function

from typing import List


def Encode(code):
    # type: (int) -> str
    """Return utf-8 encoded bytes from a unicode code point.

    Based on https://stackoverflow.com/a/23502707
    """
    num_cont_bytes = 0

    if code <= 0x7F:
        return chr(code & 0x7F)  # ASCII

    elif code <= 0x7FF:
        num_cont_bytes = 1
    elif code <= 0xFFFF:
        num_cont_bytes = 2
    else:
        # What about the check code <= 0x10FFFF ?
        # - it happens in statically parsed $'' u''
        # - but not dynamically parsed echo -e / printf, following bash/zsh
        num_cont_bytes = 3

    bytes_ = []  # type: List[int]
    for _ in xrange(num_cont_bytes):
        bytes_.append(0x80 | (code & 0x3F))
        code >>= 6

    b = (0x1E << (6 - num_cont_bytes)) | (code & (0x3F >> num_cont_bytes))
    bytes_.append(b)
    bytes_.reverse()

    # mod 256 because Python ints don't wrap around!
    tmp = [chr(byte & 0xFF) for byte in bytes_]
    return ''.join(tmp)
