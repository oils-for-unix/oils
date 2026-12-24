#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import pipe_table_compat  # module under test
from doctools.util import M


class PipeTableCompatTest(unittest.TestCase):

    def testToUlTable(self):
        md = M('''
            Before

            | File | What |
            |---|---|
            | [a.py](a.py) | does \\| things |
            |  | empty first cell |

            After
            ''')
        expected = M('''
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
            ''')
        self.assertEqual(expected, pipe_table_compat.ToUlTable(md))

        # Not a table without the delimiter row
        md = M('''
            | a | b |
            | c | d |
            ''')
        self.assertEqual(md, pipe_table_compat.ToUlTable(md))

        # Not a table in a code block, like in doc/ul-table-compare.md
        md = M('''
            ```
            | a | b |
            | --- | --- |
            ```
            ''')
        self.assertEqual(md, pipe_table_compat.ToUlTable(md))

        md = M('''
                | a | b |
                | --- | --- |
            ''')
        self.assertEqual(md, pipe_table_compat.ToUlTable(md))

        # A table after a code block is converted
        md = M('''
            ```
            code
            ```
            | a |
            |---|
            ''')
        self.assertIn('- thead', pipe_table_compat.ToUlTable(md))


if __name__ == '__main__':
    unittest.main()
