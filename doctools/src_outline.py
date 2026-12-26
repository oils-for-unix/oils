#!/usr/bin/env python2
"""src_outline.py: Outlines of source files, as data

    SourceCode(path, lines)  Python classes and functions, or shell functions
    Headings(html)           h2 to h4 of rendered Markdown, which get ids

Both return a list of (indent, label HTML, anchor).  src_tree.py renders them.

TODO: Fold code outlining into micro_syntax, with the "coarse parsing"
paradigm of oils.vim.  The lexer already knows where the comments and strings
are, so it could find definitions and their extents for every language, not
just Python and shell, in the same pass that counts significant lines.
"""
from __future__ import print_function

import re

from doctools import cmark
from doctools import html_lib
from vendor.typing import List, Set, Tuple

# A class or def.  SourceCode() uses the indent to show only top-level defs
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


def SourceCode(path, lines):
    # type: (str, List[str]) -> List[Tuple[int, str, str]]
    """Python classes, functions and methods, or shell functions.

    Returns a list of (indent, label, anchor), where the anchor is the id of
    the line.  Examples:

      class Foo:            -> (0, 'Foo', 'L1')
          def Bar(self):    -> (1, 'Bar()', 'L2')
              def Inner():  -> skipped, since it's nested
      def main():           -> (0, 'main()', 'L5')

      my-func() {           -> (0, 'my-func', 'L1')    # shell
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


def Headings(html_str):
    # type: (str) -> Tuple[str, List[Tuple[int, str, str]]]
    """Give h2 to h4 an id, and return the outline that links to them.

    The headings are found by cmark.TocExtractor, and the anchors are made by
    html_lib.PrettyHref(), like the TOC of the docs on oils.pub.  So #anchors
    work the same way there, here, and on Github.  Example:

      <h2>The <code>echo</code> builtin</h2>
    ->
      <h2 id="the-echo-builtin">The <code>echo</code> builtin</h2>

    with the outline entry

      (0, 'The <code>echo</code> builtin', 'the-echo-builtin')

    The label keeps tags like <code>, but drops <a>, since links can't be
    nested.  A heading that already has an id keeps it.
    """
    parser = cmark.TocExtractor()
    parser.feed(html_str)
    lines = html_str.splitlines(True)

    outline = []  # type: List[Tuple[int, str, str]]
    seen = set()  # type: Set[str]
    for line_num, tag, css_id, html_parts, text_parts in parser.headings:
        if css_id:
            anchor = css_id
        else:
            # A heading that appears twice gets #foo and #foo-2
            pretty = html_lib.PrettyHref(''.join(text_parts))
            anchor = pretty
            i = 2
            while anchor in seen:
                anchor = '%s-%d' % (pretty, i)
                i += 1
            # cmark puts each heading on its own line
            j = line_num - 1
            lines[j] = lines[j].replace('<%s>' % tag,
                                        '<%s id="%s">' % (tag, anchor), 1)
        seen.add(anchor)

        indent = int(tag[1]) - 2  # h2 -> 0
        outline.append((indent, ''.join(html_parts), anchor))

    return ''.join(lines), outline
