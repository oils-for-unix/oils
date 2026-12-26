#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import util  # module under test


class UtilTest(unittest.TestCase):

    def testIsRelativePath(self):
        for url in ['..', 'a.html', 'a/b.html', './', 'a/b:c', 'a?x#y']:
            self.assertTrue(util.IsRelativePath(url), url)
        for url in [
                # absolute URI, with a scheme
                'https://oils.pub/',
                'mailto:a@example.com',
                # network-path
                '//oils.pub/',
                # absolute-path
                '/',
                '/www/',
                # same-document
                '#frag',
                '?q',
                '',
        ]:
            self.assertFalse(util.IsRelativePath(url), url)


if __name__ == '__main__':
    unittest.main()
