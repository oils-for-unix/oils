#!/usr/bin/env python2
"""src_tree_md.py: Render Markdown files for the source tree

    Render(path, root_node, pipe_tables)  -> (HTML, outline)

Links to files in the tree point at their pages, like plan.py -> plan.py.html.
The CSS is web/src-tree-md.css.
"""
from __future__ import print_function

import cStringIO
import os
import re
import urllib
import urlparse
try:
    import html
except ImportError:
    import cgi as html  # type: ignore

from vendor.typing import Dict, List, Optional, Tuple, TYPE_CHECKING

from doctools import cmark
from doctools import pipe_table_compat
from doctools import split_doc
from doctools import src_outline
from doctools.util import log, IsRelativePath
from vendor import jsontemplate

if TYPE_CHECKING:
    from doctools.src_tree import DirNode

T = jsontemplate.Template


def _Lookup(root_node, path):
    # type: (DirNode, str) -> Tuple[Optional[DirNode], Optional[Dict[str, str]]]
    """Find a path in the tree.

    Returns (dir node, None) for a dir, (None, attrs) for a file, or (None,
    None) if it's not in the tree.
    """
    if path == '.':
        return root_node, None

    parts = path.split('/')
    node = root_node
    for part in parts[:-1]:
        node = node.dirs.get(part)
        if node is None:
            return None, None

    last = parts[-1]
    if last in node.dirs:
        return node.dirs[last], None
    return None, node.files.get(last)


# An href attribute.  FixLinks() parses the URL with urlparse.
HREF_RE = re.compile(
    r'''
    href="
    ( [^"]* )   # the URL, which is HTML-escaped
    "
    ''', re.VERBOSE)


def FixLinks(html_str, rel_dir, root_node):
    # type: (str, str, DirNode) -> str
    """Point the relative links of a README at pages in the tree.

    plan.py -> plan.py.html, and doc/ -> doc/index.html
    """

    def Repl(m):
        href = m.group(1)
        if not IsRelativePath(href):
            return m.group(0)  # https://, mailto:, /x, or #frag

        scheme, netloc, path, query, frag = urlparse.urlsplit(href)

        # a%20b.md is the file 'a b.md'.  A path with & is HTML-escaped as
        # &amp; here, so it won't be found; that's OK.
        tree_path = os.path.normpath(
            os.path.join(rel_dir, urllib.unquote(path)))
        dir_node, attrs = _Lookup(root_node, tree_path)
        if dir_node is not None:
            path = path.rstrip('/') + '/index.html'
        elif attrs is not None and not attrs.get('raw'):
            path += '.html'
        else:
            return m.group(0)  # a raw file, or not in the tree

        # Keep the ?query and #frag
        return 'href="%s"' % urlparse.urlunsplit(
            (scheme, netloc, path, query, frag))

    return HREF_RE.sub(Repl, html_str)


# Like Github: a table with the names as the header, and one row
FRONT_MATTER_T = T("""\
{.section pairs}
<table class="front-matter">
  <thead>
    <tr>
      {.repeated section @}
      <th>{name}</th>
      {.end}
    </tr>
  </thead>
  <tr>
    {.repeated section @}
    <td>{value}</td>
    {.end}
  </tr>
</table>
{.end}
""",
                   default_formatter='html')


def FrontMatterTable(pairs):
    # type: (List[Tuple[str, str]]) -> str
    return FRONT_MATTER_T.expand(
        {'pairs': [{
            'name': name,
            'value': value
        } for name, value in pairs]})


def Render(path, root_node, pipe_tables, toc=True):
    # type: (str, DirNode, bool, bool) -> Tuple[str, List[Tuple[int, str, str]]]
    """Markdown -> HTML, with links pointing into the tree, and its outline.

    Args:
      pipe_tables: convert | a | b | tables, which cmark doesn't support
      toc: False to drop <div id="toc">, for pages with an outline sidebar
    """
    with open(path) as f:
        md = f.read()
    if not toc:
        md = md.replace('<div id="toc">', '<div>')
    if pipe_tables:
        md = pipe_table_compat.ToUlTable(md)

    front_matter = []  # type: List[Tuple[str, str]]
    f = cStringIO.StringIO(md)
    if f.readline().strip() == '---':
        try:
            front_matter = split_doc.ParseFrontMatter(f)
            md = f.read()
        except RuntimeError:
            pass  # not front matter, e.g. a horizontal rule

    cmark_opts, _ = cmark.Options().parse_args([])
    html_f = cStringIO.StringIO()
    try:
        cmark.Render(cmark_opts, {}, cStringIO.StringIO(md), html_f)
    except Exception as e:  # e.g. htm8.ParseError from a ul-table
        log('Error rendering %s: %s', path, e)
        return '<p>(Error rendering Markdown: %s)</p>' % html.escape(
            str(e)), []

    h, outline = src_outline.Headings(
        FixLinks(html_f.getvalue(), os.path.dirname(path), root_node))
    return FrontMatterTable(front_matter) + h, outline
