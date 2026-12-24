#!/usr/bin/env python2
"""github_table.py: GitHub-style Markdown tables -> ul-table

    | File   | What      |
    |--------|-----------|
    | foo.py | does this |

cmark 0.29 doesn't support these tables, but READMEs in other repos use them.
So we convert them to ul-table (doc/ul-table.md), which doctools/cmark.py
understands.
"""
from __future__ import print_function

import re

from vendor.typing import List

# A row of a table, like | a | b |, or the delimiter row under the header,
# like |---|:--:|.  4 spaces of indent is a code block, not a table.
PIPE_ROW_RE = re.compile(r'^ {0,3}\|')
DELIM_ROW_RE = re.compile(r'^ {0,3}\|?(\s*:?-+:?\s*\|)*\s*:?-+:?\s*\|?\s*$')

# Tables in a fenced code block are examples, not tables
FENCE_RE = re.compile(r'^ {0,3}(```|~~~)')


def _Cells(line):
    # type: (str) -> List[str]
    line = line.strip()
    if line.startswith('|'):
        line = line[1:]
    if line.endswith('|') and not line.endswith('\\|'):
        line = line[:-1]

    cells = []
    for cell in re.split(r'(?<!\\)\|', line):  # split on | but not \|
        cell = cell.strip().replace('\\|', '|')
        # In CommonMark, an empty list item can't interrupt a paragraph like
        # '- thead'
        cells.append(cell or '&nbsp;')
    return cells


def ToUlTable(md):
    # type: (str) -> str
    """Convert the tables in a Markdown doc to ul-table.

    The cells of a ul-table are still Markdown.  Alignment like |:--:| is
    ignored.
    """
    lines = md.splitlines()
    out = []  # type: List[str]
    in_fence = False
    n = len(lines)
    i = 0
    while i < n:
        line = lines[i]
        if FENCE_RE.match(line):
            in_fence = not in_fence

        if (not in_fence and PIPE_ROW_RE.match(line) and i + 1 < n and
                DELIM_ROW_RE.match(lines[i + 1])):
            out.extend(['<table>', '', '- thead'])
            out.extend('  - %s' % c for c in _Cells(line))
            i += 2  # skip the delimiter row

            while i < n and PIPE_ROW_RE.match(lines[i]):
                out.append('- tr')
                out.extend('  - %s' % c for c in _Cells(lines[i]))
                i += 1
            out.extend(['', '</table>', ''])
            continue

        out.append(line)
        i += 1
    return '\n'.join(out) + '\n'
