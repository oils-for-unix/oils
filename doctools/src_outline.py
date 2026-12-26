#!/usr/bin/env python2
"""src_outline.py: Outlines of source files, as data

    Code(path, lines)   Python classes and functions, or shell functions
    Headings(html)      h2 to h4 of rendered Markdown, which get ids

Both return a list of (indent, label HTML, anchor).  src_tree.py renders them.
"""
from __future__ import print_function

import re

from vendor.typing import List, Set, Tuple

# A class or def.  CodeOutline() uses the indent to show only top-level defs
# and methods, not nested functions.
PY_DEF_RE = re.compile(
    r'''
    ^ ( [ ]* )            # indent, 4 spaces per level
    ( class | def ) [ ]
    ( \w+ )               # name
    ''', re.VERBOSE)

# A shell function like f() or my-func(), at the start of a line.  Indented
# ones are nested functions, or text in a here doc, so we skip them.
# 'function f {' isn't detected.
SH_FUNC_RE = re.compile(
    r'''
    ^ ( [A-Za-z_] [\w-]* )  # name, which may have - in shell
    \(\)
    ''', re.VERBOSE)
SHELL_EXTS = ('.sh', '.bash', '.osh', '.ysh')


def Code(path, lines):
    # type: (str, List[str]) -> List[Tuple[int, str, str]]
    """Python classes, functions and methods, or shell functions.

    Returns a list of (indent, label HTML, anchor).
    """
    outline = []  # type: List[Tuple[int, str, str]]
    in_class = False
    for i, line in enumerate(lines, 1):
        if path.endswith('.py'):
            m = PY_DEF_RE.match(line)
            if not m:
                continue
            indent = len(m.group(1)) // 4
            if indent == 0:
                in_class = m.group(2) == 'class'
            elif indent > 1 or not in_class:
                continue  # only top-level defs, and methods
            label = m.group(3) if m.group(2) == 'class' else m.group(3) + '()'
            outline.append((indent, label, 'L%d' % i))

        elif path.endswith(SHELL_EXTS):
            m = SH_FUNC_RE.match(line)
            if m:
                outline.append((0, m.group(1), 'L%d' % i))
    return outline


H_RE = re.compile(r'<h([2-4])>(.*?)</h\1>', re.S)
TAG_RE = re.compile(r'<[^>]+>')


def Headings(html_str):
    # type: (str) -> Tuple[str, List[Tuple[int, str, str]]]
    """Give h2 to h4 an id, and return the outline that links to them."""
    outline = []  # type: List[Tuple[int, str, str]]
    seen = set()  # type: Set[str]

    def Repl(m):
        level = int(m.group(1))
        inner = m.group(2)

        label = TAG_RE.sub('', inner)  # still HTML, e.g. &amp;
        anchor = re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')
        unique = anchor
        i = 2
        while unique in seen:
            unique = '%s-%d' % (anchor, i)
            i += 1
        seen.add(unique)

        outline.append((level - 2, label, unique))
        return '<h%d id="%s">%s</h%d>' % (level, unique, inner, level)

    return H_RE.sub(Repl, html_str), outline
