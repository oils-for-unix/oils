#!/usr/bin/env python2
from __future__ import print_function

import unittest

from data_lang import utf8  # module under test


class Utf8Test(unittest.TestCase):

    def testEncode(self):
        # type: () -> None
        CASES = [
            (u'\u0065'.encode('utf-8'), 0x0065),
            (u'\u0100'.encode('utf-8'), 0x0100),
            (u'\u1234'.encode('utf-8'), 0x1234),
            (u'\U00020000'.encode('utf-8'), 0x00020000),
            # Boundaries between 1, 2, 3, and 4 bytes
            ('\x7f', 0x7F),
            ('\xc2\x80', 0x80),
            ('\xdf\xbf', 0x7FF),
            ('\xe0\xa0\x80', 0x800),
            ('\xef\xbf\xbf', 0xFFFF),
            ('\xf0\x90\x80\x80', 0x10000),
            ('\xf4\x8f\xbf\xbf', 0x10FFFF),
            # Out of range is checked elsewhere
            #('\xef\xbf\xbd', 0x10020000),
        ]

        for expected, code_point in CASES:
            print('Encode case %r %r' % (expected, code_point))
            self.assertEqual(expected, utf8.Encode(code_point))


if __name__ == '__main__':
    unittest.main()
