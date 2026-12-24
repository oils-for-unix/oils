#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import github_table  # module under test


class GithubTableTest(unittest.TestCase):

    def testToUlTable(self):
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
        self.assertEqual(expected, github_table.ToUlTable(md))

        # Not a table without the delimiter row
        md = '| a | b |\n| c | d |\n'
        self.assertEqual(md, github_table.ToUlTable(md))

        # Not a table in a code block, like in doc/ul-table-compare.md
        md = '```\n| a | b |\n| --- | --- |\n```\n'
        self.assertEqual(md, github_table.ToUlTable(md))
        md = '    | a | b |\n    | --- | --- |\n'
        self.assertEqual(md, github_table.ToUlTable(md))

        # A table after a code block is converted
        md = '```\ncode\n```\n| a |\n|---|\n'
        self.assertIn('- thead', github_table.ToUlTable(md))


if __name__ == '__main__':
    unittest.main()
