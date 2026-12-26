#!/usr/bin/env python2
"""pipe_table_compat.py: Markdown pipe tables -> ul-table

    | File   | What      |
    |--------|-----------|
    | foo.py | does this |

cmark 0.29 doesn't support these tables, but READMEs in other repos use them.
They're defined in the GitHub Flavored Markdown spec:

    https://github.github.com/gfm/#tables-extension-

So we convert them to ul-table (doc/ul-table.md), which doctools/cmark.py
understands.
"""
from __future__ import print_function

import re

from vendor.typing import List

# A row of a table, like | a | b |.  4 spaces of indent is a code block, not a
# table.
PIPE_ROW_RE = re.compile(r'^ {0,3}\|')

# The delimiter row under the header, like |---|:--:|
#
# GFM spec: "The delimiter row consists of cells whose only content are
# hyphens (-), and optionally, a leading or trailing colon (:), or both"
#
# So it has only these 4 chars: | between cells, : for alignment, - and space.
# We don't check the structure of each cell, because it's only checked after a
# header row that starts with |.
#
# Note: in re.VERBOSE, a space inside [] is literal.
DELIM_ROW_RE = re.compile(
    r'''
    ^ [ ]{0,3}      # up to 3 spaces of indent
    (?= [|:\-] )    # then not a space; 4 spaces is a code block
    [|:\- ]*        # any of the 4 chars
    -               # at least one -, so | : | isn't a delimiter row
    [|:\- ]*        # any of the 4 chars
    $
    ''', re.VERBOSE)

# A table row is a sequence of these tokens.  findall() returns all of them,
# because each one matches at least one char.
#
# GFM spec: "include a pipe in a cell's content by escaping it".  Other
# backslash escapes are left for the Markdown parser, so \\| is a \ and then an
# escaped |, like cmark-gfm.
CELL_TOKEN_RE = re.compile(
    r'''
      \\ \|         # escaped pipe \|, part of a cell
    | \|            # pipe, between cells
    | [^|\\]+       # other chars, part of a cell
    | \\            # a backslash not before |, part of a cell
    ''', re.VERBOSE)


# Tables in a fenced code block are examples, not tables
FENCE_RE = re.compile(r'^ {0,3}(```|~~~)')


def _Cells(line):
    # type: (str) -> List[str]
    cells = ['']
    for tok in CELL_TOKEN_RE.findall(line.strip()):
        if tok == '|':
            cells.append('')  # start a new cell
        elif tok == '\\|':
            cells[-1] += '|'
        else:
            cells[-1] += tok

    # The leading and trailing | are optional.  If present, they leave an empty
    # cell at the start or end.
    if cells[0] == '':
        cells.pop(0)
    if len(cells) > 1 and cells[-1] == '':
        cells.pop()

    # In CommonMark, an empty list item can't interrupt a paragraph like
    # '- thead', so use &nbsp;
    return [cell.strip() or '&nbsp;' for cell in cells]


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
