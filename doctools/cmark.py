#!/usr/bin/env python2
"""Convert Markdown to HTML, with our enhancements

- Parse the HTML
- insert a TOC
- <pstrip> hack - This is obsolete with ul-table, but old oilshell.org blog
  posts use it.
- Expand $xref links
- Highlight code blocks

I started from cmark-0.28.3/wrappers/wrapper.py.
"""
from __future__ import print_function

import cgi
import json
import optparse
import os
import pprint
import subprocess
import sys

from _devbuild.gen.htm8_asdl import h8_id
from data_lang import htm8
from doctools import html_lib
from doctools import doc_html  # templates
from doctools import oils_doc
from doctools import ul_table

if sys.version_info.major == 2:
    from typing import Any, List, Dict, Tuple, Union, Optional, IO


def log(msg, *args):
    # type: (str, Any) -> None
    if args:
        msg = msg % args

    if 0:
        print(msg, file=sys.stderr)


this_dir = os.path.abspath(os.path.dirname(sys.argv[0]))
NEW_CMARK_WEDGE_DIR = os.path.join(this_dir,
                                   '../../oils.DEPS/wedge/cmark/0.29.0')

OLD_CMARK_WEDGE_DIR = '/wedge/oils-for-unix.org/pkg/cmark/0.29.0'


def cmark_bin(md):
    # type: (str) -> str

    b1 = os.path.join(NEW_CMARK_WEDGE_DIR, 'bin/cmark')
    b2 = os.path.join(OLD_CMARK_WEDGE_DIR, 'bin/cmark')
    if os.path.exists(b1):
        cmark_path = b1
    elif os.path.exists(b2):
        cmark_path = b2
    else:
        raise AssertionError('bin/cmark not found')

    # Need to render raw HTML
    p = subprocess.Popen([cmark_path, '--unsafe'],
                         stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE)
    stdout, _ = p.communicate(input=md)
    return stdout


# make targets for these, regardless of whether the TOC links to them.
H_TAGS = ['h2', 'h3', 'h4']


class Heading(object):
    """An h2, h3, or h4 found by FindHeadings()."""

    def __init__(self, tag, css_id, start_pos, name_pos):
        # type: (str, Optional[str], int, int) -> None
        self.tag = tag
        self.css_id = css_id  # <h2 id="foo">, or None
        # Offset of the < in <h2
        self.start_pos = start_pos
        # Offset just past the tag name h2, i.e. the space or > after it.  We
        # can insert attributes like id="foo" there.
        self.name_pos = name_pos

        # The label is like innerHTML.  There can be <code> annotations and so
        # forth.  The text is for html_lib.PrettyHref().
        self.html_parts = []  # type: List[str]
        self.text_parts = []  # type: List[str]


def _IsDivWithId(lx, css_id):
    # type: (htm8.Lexer, str) -> bool
    """Is the tag exactly <div id="css_id">, with no other attributes?"""
    return lx.TagNameEquals('div') and lx.AllAttrsRaw() == [('id', css_id)]


def RemovePStrip(html_str):
    # type: (str) -> str
    """Remove <p><pstrip> and </pstrip></p>, keeping the text inside.

    When we embed CommonMark in an HTML block, the text becomes a <p>
    paragraph, which adds margins:

        <td>

        **Markdown** text       ->   <td>
                                     <p><strong>Markdown</strong> text</p>
        </td>                        </td>

    The <p> makes each table row taller.

    The hack is to wrap the text in <pstrip>, and then remove both tags here:

        <td>

        <pstrip>**Markdown** text</pstrip>    ->   <td>
                                                   <strong>Markdown</strong> text
        </td>                                      </td>

    Old blog posts on oilshell.org use this in <td> and <div>.  New docs should
    use ul-table, which doesn't have this problem.
    """
    html_str = html_str.replace('<p><pstrip>', '')
    html_str = html_str.replace('</pstrip></p>', '')
    return html_str


def FindHeadings(html_str):
    # type: (str) -> Tuple[List[Heading], int, int]
    """Find h2 to h4, and where the TOC goes.

    Returns (headings, toc_pos, dense_toc_pos), where toc_pos is where
    <div id="toc"> starts, or -1.  Likewise for <div id="dense-toc">.

    The label of a heading drops <a> tags, since links can't be nested.

    The old TocExtractor used the stdlib HTMLParser, and this matches it, so
    #frag-ids don't change:

    - Entities like &amp; are in the label, but not the text
    - Char refs like &#39; and comments are dropped from both
    - Values like id="a&amp;b" aren't unescaped
    """
    headings = []  # type: List[Heading]
    toc_pos = -1
    dense_toc_pos = -1

    lx = htm8.Lexer(html_str)
    cur = None  # type: Optional[Heading]  # the heading we're inside

    pos = 0
    while True:
        tok_id, end_pos = lx.Read()
        if tok_id == h8_id.EndOfStream:
            break
        if tok_id == h8_id.Invalid:
            raise htm8.LexError('FindHeadings() got invalid token', html_str,
                                end_pos)

        if tok_id in (h8_id.StartTag, h8_id.StartEndTag):
            tag = lx.CanonicalTagName()
            if _IsDivWithId(lx, 'toc'):
                toc_pos = pos
            elif _IsDivWithId(lx, 'dense-toc'):
                dense_toc_pos = pos

            # Drop <a>, since the label goes inside <a href="#frag"> in the
            # TOC, and links can't be nested.  Its text is kept.
            if cur and tag != 'a':
                cur.html_parts.append(html_str[pos:end_pos])

            if tag in H_TAGS:
                cur = Heading(tag, lx.GetAttrRaw('id'), pos, lx.TagNamePos())
                headings.append(cur)

        elif tok_id == h8_id.EndTag:
            tag = lx.CanonicalTagName()
            if tag in H_TAGS:
                cur = None
            if cur and tag != 'a':  # drop </a>, as above
                cur.html_parts.append(html_str[pos:end_pos])

        elif cur:
            if tok_id == h8_id.CharEntity:
                cur.html_parts.append(html_str[pos:end_pos])
            elif tok_id in (h8_id.RawData, h8_id.BadAmpersand,
                            h8_id.BadGreaterThan, h8_id.BadLessThan):
                cur.html_parts.append(html_str[pos:end_pos])
                cur.text_parts.append(html_str[pos:end_pos])

        pos = end_pos

    return headings, toc_pos, dense_toc_pos


def _LineStart(s, pos):
    # type: (str, int) -> int
    """The position of the start of the line that pos is on."""
    return s.rfind('\n', 0, pos) + 1


def _NextLineStart(s, pos):
    # type: (str, int) -> int
    """The position of the start of the line after the one pos is on."""
    i = s.find('\n', pos)
    return len(s) if i == -1 else i + 1


TAG_TO_CSS = {'h2': 'toclevel1', 'h3': 'toclevel2', 'h4': 'toclevel3'}

# We could just add <h2 id="foo"> attribute!  I didn't know those are valid
# anchors.
# But we insert a whole line before the heading, which keeps the output the
# same as before.
ANCHOR_FMT = '<a name="%s"></a>\n'


def _MakeTocInsertions(
        opts,  # type: Any
        toc_tags,  # type: Union[List[str], Tuple[str, str]]
        headings,  # type: List[Heading]
        anchor_positions,  # type: List[int]
        toc_insert_pos,  # type: int
        preserve_anchor_case,  # type: bool
):
    # type: (...) -> List[Tuple[int, str]]
    """Given extract headings list and TOC position, return a list of insertions.

    The insertions <div> for the TOC itself, and <a name=""> for the targets.

    Args:
      toc_tags: List of HTML tags ['h2', 'h3'] to SHOW in TOC.  But we LINK to
      all of them.
    """
    # Example:
    # <div class="toclevel2"><a href="#_toc_0">Introduction</a></div>
    #
    # Yeah it's just a flat list, and then indentation is done with CSS.  Hm
    # that's easy.

    toc_lines = ['<div id="toctitle">Table of Contents</div>\n']
    insertions = []

    i = 0
    for h, anchor_pos in zip(headings, anchor_positions):
        css_class = TAG_TO_CSS[h.tag]

        # Add BOTH href, for stability.
        numeric_href = 'toc_%d' % i

        # If there was an explicit CSS ID written by the user, use that as the href.
        # I used this in the blog a few times.

        pretty_href = html_lib.PrettyHref(
            ''.join(h.text_parts), preserve_anchor_case=preserve_anchor_case)

        if h.css_id:  # A FEW OLD BLOG POSTS USE an explicit CSS ID
            toc_href = h.css_id
        else:
            # Always use the pretty version now.  The old numeric version is still a
            # target, but not in the TOC.
            toc_href = pretty_href

        line = '  <div class="%s"><a href="#%s">%s</a></div>\n' % (
            css_class, toc_href, ''.join(h.html_parts))
        if h.tag in toc_tags:
            toc_lines.append(line)

        targets = []
        if opts.toc_pretty_href:  # NEW WAY
            targets.append(ANCHOR_FMT % pretty_href)
        elif h.css_id:  # Old blog explicit
            targets.append(ANCHOR_FMT % h.css_id)
            targets.append(ANCHOR_FMT % numeric_href)
        else:  # Old blog implicit
            targets.append(ANCHOR_FMT % pretty_href)  # Include the NEW WAY too
            targets.append(ANCHOR_FMT % numeric_href)

        insertions.append((anchor_pos, ''.join(targets)))

        i += 1

    toc_insert = (toc_insert_pos, ''.join(toc_lines))
    insertions.insert(0, toc_insert)  # The first insertion is TOC

    return insertions


def _MakeTocInsertionsDense(
        headings,  # type: List[Heading]
        anchor_positions,  # type: List[int]
        toc_insert_pos,  # type: int
        preserve_anchor_case,  # type: bool
):
    # type: (...) -> List[Tuple[int, str]]
    """For the dense-toc style with columns, used by doc/ref

    The style above is simpler: it outputs a div for every line:

        <div id="toctitle">Table of Contents</div>

        <div class="toclevel1><a ...> Level 1 </a></div>
          <div class="toclevel2><a ...> 1.A </a></div>
          <div class="toclevel2><a ...> 1.B </a></div>
        <div class="toclevel1><a ...> Level 2 </a></div>
          ...

    We want something like this:

        <div id="dense-toc-title">Table of Contents</div>

        <div class="dense-toc-group"> 
          <a ...> Level 1 </a> <br/>

          <a class="dense-toc-h3" ...> 1.A </a> <br/>
          <a class="dense-toc-h3" ...> 1.B </a> <br/>

        </div>  # NO BREAKING within this div

        <div class="dense-toc-group"> 
          <a ...> Level 2 </a> <br/>
        </div>
    """

    # [(anchor_html, toc_href, [(anchor_html, toc_href), ...]), ...]
    heading_tree = []  # type: List[Tuple[str, str, List[Tuple[str, str]]]]
    current_h2 = None  # type: Optional[Tuple[str, str, List[Tuple[str, str]]]]

    insertions = []

    for h, anchor_pos in zip(headings, anchor_positions):

        pretty_href = html_lib.PrettyHref(
            ''.join(h.text_parts), preserve_anchor_case=preserve_anchor_case)

        if h.css_id:  # doc/ref can use <h3 id="explicit"></h3>
            toc_href = h.css_id
        else:
            # Always use the pretty version now.  The old numeric version is still a
            # target, but not in the TOC.
            toc_href = pretty_href

        anchor_html = ''.join(h.html_parts)

        # Create a two level tree
        if h.tag == 'h2':
            current_h2 = (anchor_html, toc_href, [])
            heading_tree.append(current_h2)
        elif h.tag == 'h3':
            assert current_h2 is not None, "h3 shouldn't come before any h2"
            current_h2[2].append((anchor_html, toc_href))

        # Insert the target <a name="">
        insertions.append((anchor_pos, ANCHOR_FMT % pretty_href))

        #print('%d %s %s %s %s' % (anchor_pos, h.tag, h.css_id, h.html_parts, h.text_parts))

    if 1:
        log('Heading Tree:')
        log(pprint.pformat(heading_tree))
        log('')

    toc_lines = ['<div id="dense-toc-title">In This Chapter</div>\n']
    toc_lines.append('<div id="dense-toc-cols">\n')

    for h2_html, h2_href, children in heading_tree:
        toc_lines.append('<div class="dense-toc-group">\n')
        toc_lines.append('  <a href="#%s">%s</a> <br/>\n' % (h2_href, h2_html))
        for h3_html, h3_href in children:
            toc_lines.append(
                '  <a class="dense-toc-h3" href="#%s">%s</a> <br/>\n' %
                (h3_href, h3_html))
        toc_lines.append('</div>\n')

    toc_lines.append('</div>\n')

    if 1:
        log('TOC lines')
        log(pprint.pformat(toc_lines))
        log('')

    toc_insert = (toc_insert_pos, ''.join(toc_lines))
    insertions.insert(0, toc_insert)  # The first insertion is TOC

    return insertions


def _MakeTocLink(toc_link, toc_insert_pos):
    # type: (Optional[str], int) -> List[Tuple[int, str]]
    """Instead of a TOC, a link to a page that has one, or nothing."""
    if toc_link is None:
        return []
    href = cgi.escape(toc_link, True)
    link = ('<div id="toctitle"><a href="%s">Table of Contents</a></div>\n' %
            href)
    return [(toc_insert_pos, link)]


def _ApplyInsertions(html, insertions, out_file):
    # type: (str, List[Tuple[int, str]], IO[str]) -> None
    """Write html, with the text of each (pos, text) inserted at pos."""
    out = htm8.Output(html, out_file)
    # Stable sort, so the TOC comes before an anchor at the same position
    for pos, text in sorted(insertions, key=lambda ins: ins[0]):
        out.PrintUntil(pos)
        out.Print(text)
    out.PrintTheRest()


def Render(
        opts,  # type: Any
        meta,  # type: Dict[str, Any]
        in_file,  # type: IO[str]
        out_file,  # type: IO[str]
        use_fastlex=True,  # type: bool
        debug_out=None,  # type: Optional[Any]
        insert_toc=True,  # type: bool
        toc_link=None,  # type: Optional[str]
):
    # type: (...) -> None
    """
    Args:
      insert_toc: False to leave <div id="toc"> and <div id="dense-toc">
        empty, e.g. for src-tree pages, which have an outline sidebar
      toc_link: when insert_toc is False, put a link to this URL there
        instead, e.g. 'README.md.html' for a page that has the outline
    """
    if debug_out is None:
        debug_out = []

    # First convert to HTML
    html = cmark_bin(in_file.read())
    #print(html, file=sys.stderr)

    # Now process HTML with oils_doc
    if use_fastlex:
        # Note: extract code BEFORE doing the HTML highlighting.
        if opts.code_block_output:
            with open(opts.code_block_output, 'w') as f:
                f.write('# %s: code blocks extracted from Markdown/HTML\n\n' %
                        opts.code_block_output)
                oils_doc.ExtractCode(html, f)

        html = ul_table.RemoveComments(html)

        html = RemovePStrip(html)

        try:
            html = ul_table.ReplaceTables(html)
        except htm8.ParseError as e:
            print('Error rendering file %r' % in_file, file=sys.stderr)
            raise

        # Expand $xref, etc.
        html = oils_doc.ExpandLinks(html)

        # <code> blocks
        # Including class=language-oil-help-topics
        html = oils_doc.HighlightCode(html,
                                      meta.get('default_highlighter'),
                                      debug_out=debug_out)

    # h2 is the title.  h1 is unused.
    if opts.toc_tags:
        toc_tags = opts.toc_tags
    else:
        toc_tags = ('h3', 'h4')

    headings, toc_pos, dense_toc_pos = FindHeadings(html)

    log('')
    log('*** HTML headings:')
    for h in headings:
        log('%s %s %r', h.tag, h.css_id, ''.join(h.html_parts))

    preserve_anchor_case = bool(meta.get('preserve_anchor_case', ''))

    # Anchors go on a line before each heading, and the TOC goes on the line
    # after the <div>
    anchor_positions = [_LineStart(html, h.start_pos) for h in headings]

    if toc_pos != -1:
        insert_pos = _NextLineStart(html, toc_pos)
        if insert_toc:
            insertions = _MakeTocInsertions(opts, toc_tags, headings,
                                            anchor_positions, insert_pos,
                                            preserve_anchor_case)
        else:
            insertions = _MakeTocLink(toc_link, insert_pos)
    elif dense_toc_pos != -1:
        insert_pos = _NextLineStart(html, dense_toc_pos)
        if insert_toc:
            insertions = _MakeTocInsertionsDense(headings, anchor_positions,
                                                 insert_pos,
                                                 preserve_anchor_case)
        else:
            insertions = _MakeTocLink(toc_link, insert_pos)
    else:  # No TOC div
        insertions = []

    if not insertions:
        out_file.write(html)  # Pass through
        return

    log('')
    log('*** Text Insertions:')
    for ins in insertions:
        log('%s', ins)

    log('')
    log('*** Output:')

    _ApplyInsertions(html, insertions, out_file)


def Options():
    # type: () -> Any
    p = optparse.OptionParser('cmark.py [options]')

    p.add_option('--common-mark',
                 action='store_true',
                 default=False,
                 help='Only do CommonMark conversion')

    p.add_option(
        '--toc-pretty-href',
        action='store_true',
        default=False,
        help='Generate textual hrefs #like-this rather than like #toc10')
    p.add_option('--toc-tag',
                 dest='toc_tags',
                 action='append',
                 default=[],
                 help='h tags to include in the TOC, e.g. h2 h3')
    p.add_option('--disable-fastlex',
                 dest='disable_fastlex',
                 action='store_true',
                 default=False,
                 help='Hack for old blog posts')

    p.add_option('--code-block-output',
                 dest='code_block_output',
                 default=None,
                 help='Extract and print code blocks to this file')

    return p


# width 40 by default
DEFAULT_META = {'body_css_class': 'width40'}


def main(argv):
    # type: (List[str]) -> None
    o = Options()
    opts, argv = o.parse_args(argv)
    assert all(tag.startswith('h') for tag in opts.toc_tags), opts.toc_tags

    if opts.common_mark:
        print(cmark_bin(sys.stdin.read()))
        return

    meta = dict(DEFAULT_META)

    if len(argv) == 3:
        # Oils docs take 2 args: JSON and content HTML
        with open(argv[1]) as f:
            meta.update(json.load(f))

        # Docs have a special header and footer.
        with open(argv[2]) as content_f:
            doc_html.Header(meta, sys.stdout, draft_warning=True)
            Render(opts, meta, content_f, sys.stdout)
            doc_html.Footer(meta, sys.stdout)
    else:
        # Filter usage for blog and for benchmarks.

        # Metadata is optional here
        try:
            with open(argv[1]) as f:
                meta.update(json.load(f))
        except IndexError:
            pass

        # Old style for blog: it's a filter
        Render(opts,
               meta,
               sys.stdin,
               sys.stdout,
               use_fastlex=not opts.disable_fastlex)


if __name__ == '__main__':
    main(sys.argv)
