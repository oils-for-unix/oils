#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import src_tree  # module under test
from doctools.util import M


class SrcTreeTest(unittest.TestCase):

    def testFixLinks(self):
        root = src_tree.DirNode()
        src_tree.UpdateNodes(root, ['pglu', 'plan.py'], {'lines': '10'})
        src_tree.UpdateNodes(root, ['pglu', 'big.md'], {'raw': '1'})
        src_tree.UpdateNodes(root, ['doc', 'pglu', 'README.md'], {})

        for href, expected in [
            ('plan.py', 'plan.py.html'),
            ('plan.py#L3', 'plan.py.html#L3'),
            ('big.md', 'big.md'),  # raw file
            ('../doc/pglu/', '../doc/pglu/index.html'),
            ('../doc/pglu', '../doc/pglu/index.html'),
            ('../doc/pglu/README.md', '../doc/pglu/README.md.html'),
            ('./', './index.html'),
            ('missing.py', 'missing.py'),  # not in the tree
            ('../../outside', '../../outside'),
            ('https://example.com/a.py', 'https://example.com/a.py'),
            ('#section', '#section'),
        ]:
            html = '<a href="%s">x</a>' % href
            actual = src_tree.FixLinks(html, 'pglu', root)
            self.assertEqual('<a href="%s">x</a>' % expected, actual, href)

    def testFrontMatterTable(self):
        self.assertEqual('', src_tree.FrontMatterTable([]))
        self.assertEqual(
            M('''
            <table class="front-matter">
            <thead><tr><th>title</th><th>x</th></tr></thead>
            <tr><td>A &amp; B</td><td>1</td></tr>
            </table>
            '''), src_tree.FrontMatterTable([('title', 'A & B'), ('x', '1')]))

    def testCodeOutline(self):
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
                         src_tree.CodeOutline('x.py', lines))

        lines = M('''
            f() {
              g() { echo; }
            my-func() {
            ''').splitlines(True)
        self.assertEqual([(0, 'f', 'L1'), (0, 'my-func', 'L3')],
                         src_tree.CodeOutline('x.sh', lines))

        self.assertEqual([], src_tree.CodeOutline('x.cc', lines))

    def testAddHeadingIds(self):
        h, outline = src_tree.AddHeadingIds(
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
