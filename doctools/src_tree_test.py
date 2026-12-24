#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import src_tree  # module under test


class SrcTreeTest(unittest.TestCase):

    def testPipeTablesToUlTable(self):
        md = '''\
Before

| File | What |
|---|---|
| [a.py](a.py) | does \\| things |
|  | empty first cell |

After
'''
        expected = '''\
Before

<table>

- thead
  - File
  - What
- tr
  - [a.py](a.py)
  - does | things
- tr
  - &nbsp;
  - empty first cell

</table>


After
'''
        self.assertEqual(expected, src_tree.PipeTablesToUlTable(md))

        # Not a table without the delimiter row
        md = '| a | b |\n| c | d |\n'
        self.assertEqual(md, src_tree.PipeTablesToUlTable(md))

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


    def testCodeOutline(self):
        lines = [
            'class Foo(object):\n',
            '    def __init__(self):\n',
            '        def Nested():\n',
            '            pass\n',
            'def Bar():\n',
            '    def Nested():\n',
            '        pass\n',
        ]
        self.assertEqual([(0, 'Foo', 'L1'), (1, '__init__()', 'L2'),
                          (0, 'Bar()', 'L5')],
                         src_tree.CodeOutline('x.py', lines))

        lines = ['f() {\n', '  g() { echo; }\n', 'my-func() {\n']
        self.assertEqual([(0, 'f', 'L1'), (0, 'my-func', 'L3')],
                         src_tree.CodeOutline('x.sh', lines))

        self.assertEqual([], src_tree.CodeOutline('x.cc', lines))

    def testAddHeadingIds(self):
        h, outline = src_tree.AddHeadingIds(
            '<h1>Title</h1>\n<h2>A <code>b</code></h2>\n<h3>A b</h3>\n')
        self.assertEqual(
            '<h1>Title</h1>\n<h2 id="a-b">A <code>b</code></h2>\n'
            '<h3 id="a-b-2">A b</h3>\n', h)
        self.assertEqual([(0, 'A b', 'a-b'), (1, 'A b', 'a-b-2')], outline)


if __name__ == '__main__':
    unittest.main()
