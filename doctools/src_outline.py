#!/usr/bin/env python2
"""src_outline.py: Outlines of source files, as data

    SourceCodeOutline(path, lines)  Python classes and functions, or shell
                                    functions
    DocumentOutline(html)           h2 to h4 of rendered Markdown, which get
                                    ids

SourceCodeOutline() returns (indent, label, line_num), and DocumentOutline()
returns (indent, label HTML, frag_id).  src_tree.py renders them.

TODO: Fold code outlining into micro_syntax, with the "coarse parsing"
paradigm of oils.vim.  The lexer already knows where the comments and strings
are, so it could find definitions and their extents for every language, not
just Python and shell, in the same pass that counts significant lines.
"""
from __future__ import print_function

import cgi
import cStringIO
import re

from data_lang import htm8
from doctools import cmark
from doctools import html_lib
from vendor.typing import List, Set, Tuple

# A class or def.  SourceCodeOutline() uses the indent to show only top-level
# defs and methods, not nested functions.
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


def SourceCodeOutline(path, lines):
    # type: (str, List[str]) -> List[Tuple[int, str, int]]
    """Python classes, functions and methods, or shell functions.

    Returns a list of (indent, label, line_num).  The page links to the line
    as #L12.  Examples:

      class Foo:            -> (0, 'Foo', 1)
          def Bar(self):    -> (1, 'Bar()', 2)
              def Inner():  -> skipped, since it's nested
      def main():           -> (0, 'main()', 5)

      my-func() {           -> (0, 'my-func', 1)    # shell
    """
    outline = []  # type: List[Tuple[int, str, int]]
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
            outline.append((indent, label, i))

        elif path.endswith(SHELL_EXTS):
            m = SH_FUNC_RE.match(line)
            if m:
                outline.append((0, m.group(1), i))
    return outline


def DocumentOutline(html_str):
    # type: (str) -> Tuple[str, List[Tuple[int, str, str]]]
    """Give h2 to h4 an id, and return the outline that links to them.

    The headings and their text are found by cmark.FindHeadings(), and the
    ids are made by html_lib.PrettyHref(), like the TOC of the docs on oils.pub.
    So #frag_ids work the same way there, here, and on Github.  Example:

      <h2>The <code>echo</code> builtin</h2>
    ->
      <h2 id="the-echo-builtin">The <code>echo</code> builtin</h2>

    with the outline entry

      (0, 'The <code>echo</code> builtin', 'the-echo-builtin')

    The label keeps tags like <code>, but drops <a>, since links can't be
    nested.  A heading that already has an id keeps it.
    """
    headings, _, _ = cmark.FindHeadings(html_str)

    f = cStringIO.StringIO()
    out = htm8.Output(html_str, f)
    outline = []  # type: List[Tuple[int, str, str]]
    seen = set()  # type: Set[str]
    for h in headings:
        if h.css_id:
            frag_id = h.css_id
        else:
            pretty = html_lib.PrettyHref(''.join(h.text_parts))
            frag_id = pretty
            # A heading that appears twice gets #foo and #foo-2
            i = 2
            while frag_id in seen:
                frag_id = '%s-%d' % (pretty, i)
                i += 1
            out.PrintUntil(h.name_pos)
            out.Print(' id="%s"' % cgi.escape(frag_id, True))
        seen.add(frag_id)

        indent = int(h.tag[1]) - 2  # h2 -> 0
        outline.append((indent, ''.join(h.html_parts), frag_id))

    out.PrintTheRest()
    return f.getvalue(), outline
