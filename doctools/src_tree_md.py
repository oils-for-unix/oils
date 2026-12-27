#!/usr/bin/env python2
"""src_tree_md.py: Render Markdown files for the source tree

    Render(path, root_node)  -> (HTML, outline)

Hrefs to files in the tree point at their pages, like plan.py -> plan.py.html.
The CSS is web/src-tree-md.css.
"""
from __future__ import print_function

import cgi
import cStringIO
import os
import urllib
import urlparse

from _devbuild.gen.htm8_asdl import h8_id, attr_name
from data_lang import htm8
from vendor.typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

from doctools import cmark
from doctools import pipe_table_compat
from doctools import split_doc
from doctools import src_outline
from doctools import util
from doctools.util import log
from vendor import jsontemplate

if TYPE_CHECKING:
    from doctools.src_tree import DirNode

T = jsontemplate.Template


def _Lookup(root_node, path):
    # type: (DirNode, str) -> Tuple[Optional[DirNode], Optional[Dict[str, Any]]]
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


def _FixOneHref(href, rel_dir, root_node):
    # type: (str, str, DirNode) -> Optional[str]
    """Returns the new href, or None to leave it alone."""
    if not util.IsRelativeUrl(href):
        return None  # https://, mailto:, /x, or #frag

    scheme, netloc, path, query, frag = urlparse.urlsplit(href)

    # a%20b.md is the file 'a b.md'.  A path with & is HTML-escaped as &amp;
    # here, so it won't be found; that's OK.
    tree_path = os.path.normpath(os.path.join(rel_dir, urllib.unquote(path)))
    dir_node, attrs = _Lookup(root_node, tree_path)
    if dir_node is not None:
        path = path.rstrip('/') + '/index.html'
    elif attrs is not None and not attrs['raw']:
        path += '.html'
    else:
        return None  # a raw file, or not in the tree

    # Keep the ?query and #frag
    return urlparse.urlunsplit((scheme, netloc, path, query, frag))


def _HrefSpan(attr_lx):
    # type: (htm8.AttrLexer) -> Tuple[int, int]
    """The span of the href value of a tag, or (-1, -1)."""
    while True:
        n, _, _, _ = attr_lx.ReadName()
        if n == attr_name.Ok:
            is_href = attr_lx.AttrNameEquals('href')
            _, start, end = attr_lx.ReadValue()
            if is_href and start != -1:
                return start, end
        elif n == attr_name.Done:
            return -1, -1
        else:
            raise htm8.LexError('Invalid attribute', attr_lx.s, attr_lx.pos)


def FixHrefs(html_str, rel_dir, root_node):
    # type: (str, str, DirNode) -> str
    """Point the relative hrefs of <a> tags at pages in the tree.

    plan.py -> plan.py.html, and doc/ -> doc/index.html

    Like oils_doc.ExpandLinks(), it lexes the HTML, and replaces the href of
    <a> tags.
    """
    f = cStringIO.StringIO()
    out = htm8.Output(html_str, f)
    lx = htm8.Lexer(html_str)
    attr_lx = htm8.AttrLexer(html_str)
    while True:
        tok_id, end_pos = lx.Read()
        if tok_id == h8_id.EndOfStream:
            break
        if tok_id == h8_id.Invalid:
            raise htm8.LexError('FixHrefs() got invalid token', html_str,
                                end_pos)

        if (tok_id in (h8_id.StartTag, h8_id.StartEndTag) and
                lx.TagNameEquals('a')):
            attr_lx.Init(tok_id, lx.TagNamePos(), end_pos)
            start, end = _HrefSpan(attr_lx)
            if start != -1:
                new = _FixOneHref(html_str[start:end], rel_dir, root_node)
                if new is not None:
                    out.PrintUntil(start)
                    out.Print(new)
                    out.SkipTo(end)

    out.PrintTheRest()
    return f.getvalue()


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


def Render(path,
           root_node,
           convert_pipe_tables=False,
           insert_toc=True,
           toc_link=None):
    # type: (str, DirNode, bool, bool, Optional[str]) -> Tuple[str, List[Tuple[int, str, str]]]
    """Markdown -> HTML, with links pointing into the tree, and its outline.

    Args:
      convert_pipe_tables: convert | a | b | tables, which cmark doesn't
        support, with doctools/pipe_table_compat.py
      insert_toc: False to not insert a TOC, for pages with an outline
        sidebar
      toc_link: when insert_toc is False, link to this URL instead, e.g. the
        README.md.html page with the outline, from a dir listing
    """
    with open(path) as f:
        md = f.read()
    if convert_pipe_tables:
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
        cmark.Render(cmark_opts, {},
                     cStringIO.StringIO(md),
                     html_f,
                     insert_toc=insert_toc,
                     toc_link=toc_link)
    except Exception as e:  # e.g. htm8.ParseError from a ul-table
        log('Error rendering %s: %s', path, e)
        return '<p>(Error rendering Markdown: %s)</p>' % cgi.escape(str(e)), []

    h, outline = src_outline.DocumentOutline(
        FixHrefs(html_f.getvalue(), os.path.dirname(path), root_node))
    return FrontMatterTable(front_matter) + h, outline
