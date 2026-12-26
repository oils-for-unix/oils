#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import pipe_table_compat  # module under test
from doctools.util import M


class PipeTableCompatTest(unittest.TestCase):

    def testCells(self):
        cases = [
            # The leading and trailing | are optional
            ('| a | b |', ['a', 'b']),
            ('a | b', ['a', 'b']),
            ('a | b |', ['a', 'b']),
            ('| a | b', ['a', 'b']),
            # Space around a cell is stripped
            ('|  a  |b|', ['a', 'b']),
            # \| is a | inside a cell, not a separator
            ('| a \\| x | b |', ['a | x', 'b']),
            # \\| is a \, then an escaped |, like cmark-gfm
            ('| a \\\\| x |', ['a \\| x']),
            # Other backslashes are left for the Markdown parser
            ('| \\* | a\\ |', ['\\*', 'a\\']),
            # An empty cell is &nbsp;, because an empty list item can't
            # interrupt a paragraph
            ('| | b |', ['&nbsp;', 'b']),
            ('a||b', ['a', '&nbsp;', 'b']),
            # A single cell
            ('| a |', ['a']),
        ]
        for line, expected in cases:
            self.assertEqual(expected, pipe_table_compat._Cells(line), line)

    def testDelimRow(self):
        match = [
                '|---|---|',
                # Colons for alignment, which we ignore
                '|:--|:-:|--:|',
                # Spaces are allowed around cells
                '| --- | --- |',
                # The leading and trailing | are optional
                '--- | ---',
                # One column
                '|-|',
                # Up to 3 spaces of indent
                '   |---|',
                # We don't check the structure of each cell, so this matches,
                # though GFM says it's not a delimiter row
                '|-:-|',
        ]
        no_match = [
            # A header or body row
            '| a | b |',
            # At least one - is required
            '|||',
            '| : |',
            # 4 spaces of indent is a code block
            '    |---|',
            # Other chars
            '|---|x|',
        ]
        for line in match:
            self.assertTrue(pipe_table_compat.DELIM_ROW_RE.match(line), line)
        for line in no_match:
            self.assertFalse(pipe_table_compat.DELIM_ROW_RE.match(line), line)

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
