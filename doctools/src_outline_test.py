#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import src_outline  # module under test
from doctools.util import M


class SrcOutlineTest(unittest.TestCase):

    def testCode(self):
        lines = M('''
            class Foo(object):
                def __init__(self):
                    def Nested():
                        pass
            def Bar():
                def Nested():
                    pass
            ''').splitlines(True)
        self.assertEqual([(0, 'Foo', 'L1'), (1, '__init__()', 'L2'),
                          (0, 'Bar()', 'L5')],
                         src_outline.Code('x.py', lines))

        # g() is indented, so it's skipped, like nested Python functions
        lines = M('''
            f() {
              g() { echo; }
            my-func() {
            ''').splitlines(True)
        self.assertEqual([(0, 'f', 'L1'), (0, 'my-func', 'L3')],
                         src_outline.Code('x.sh', lines))

        self.assertEqual([], src_outline.Code('x.cc', lines))

    def testHeadings(self):
        h, outline = src_outline.Headings(
            M('''
            <h1>Title</h1>
            <h2>A <code>b</code></h2>
            <h3>A b</h3>
            '''))
        self.assertEqual(
            M('''
            <h1>Title</h1>
            <h2 id="a-b">A <code>b</code></h2>
            <h3 id="a-b-2">A b</h3>
            '''), h)
        self.assertEqual([(0, 'A b', 'a-b'), (1, 'A b', 'a-b-2')], outline)


if __name__ == '__main__':
    unittest.main()
