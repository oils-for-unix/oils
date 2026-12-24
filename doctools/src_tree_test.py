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


if __name__ == '__main__':
    unittest.main()
