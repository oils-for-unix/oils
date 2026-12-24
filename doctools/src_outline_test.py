#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import src_outline  # module under test
from doctools.util import M


class SrcOutlineTest(unittest.TestCase):

    def testSourceCodeOutline(self):
        lines = M('''
            class Foo(object):
                def __init__(self):
                    def Nested():
                        pass
            def Bar():
                def Nested():
                    pass
            ''').splitlines(True)
        self.assertEqual([(0, 'Foo', 1), (1, '__init__()', 2),
                          (0, 'Bar()', 5)],
                         src_outline.SourceCodeOutline('x.py', lines))

        # g() is indented, so it's skipped, like nested Python functions
        lines = M('''
            f() {
              g() { echo; }
            my-func() {
            ''').splitlines(True)
        self.assertEqual([(0, 'f', 1), (0, 'my-func', 3)],
                         src_outline.SourceCodeOutline('x.sh', lines))

        self.assertEqual([], src_outline.SourceCodeOutline('x.cc', lines))

    def testDocumentOutline(self):
        h, outline = src_outline.DocumentOutline(
            M('''
            <h1>Title</h1>
            <h2>A <code>b</code></h2>
            <h3>A b</h3>
            <h3>OILS_VERSION &amp; <a href="x">link</a></h3>
            <h4 id="mine">Explicit</h4>
            '''))
        self.assertEqual(
            M('''
            <h1>Title</h1>
            <h2 id="a-b">A <code>b</code></h2>
            <h3 id="a-b-2">A b</h3>
            <h3 id="oils_version-link">OILS_VERSION &amp; <a href="x">link</a></h3>
            <h4 id="mine">Explicit</h4>
            '''), h)
        self.assertEqual(
            [
                (0, 'A <code>b</code>', 'a-b'),
                (1, 'A b', 'a-b-2'),
                # _ is kept, like Github.  The <a> is dropped from the label,
                # since links can't be nested.
                (1, 'OILS_VERSION &amp; link', 'oils_version-link'),
                (2, 'Explicit', 'mine'),
            ],
            outline)

    def testDocumentOutlineLexed(self):
        # The id goes right after the tag name, even with other attributes, or
        # two headings on a line
        h, outline = src_outline.DocumentOutline(
            '<h2 class="x">A</h2><h3>B</h3>\n<p>&lt;h2&gt;not a tag</p>\n')
        self.assertEqual(
            '<h2 id="a" class="x">A</h2><h3 id="b">B</h3>\n'
            '<p>&lt;h2&gt;not a tag</p>\n', h)
        self.assertEqual([(0, 'A', 'a'), (1, 'B', 'b')], outline)


if __name__ == '__main__':
    unittest.main()
