#!/usr/bin/env python2
"""cmark_test.py: Tests for cmark.py."""
from __future__ import print_function

import cStringIO
import os
import sys
import unittest
from pprint import pprint

import cmark  # module under test
from doctools.util import M

# No TOC!
SIMPLE_DOC = cStringIO.StringIO("""
hi
""")

TOC_DOC = cStringIO.StringIO("""
Title
-----

<div id="toc">
</div>

### Intro

This is an h3
in the intro.

### Part One: <code>bash</code>

Another h3.

#### Detail 1 with <a href="foo.html?a=1&b=2">link</a>

An h4.

<h4 id="detail2">Detail 2</h4>

Another h4.

### Conclusion

Concluding h3.

<!-- The blank lines here show a problem that is papered over by fill-blank-lines
     in Snip -->
<div class="highlight"><pre><span></span>
def f():
  if 0:
    return False

  if 0:
    return True
</pre></div>
""")

NEW_DOC = """
Title
=====

<div id="toc">
</div>

## One

hello h2.

### subheading `backticks`

hello H3.

#### subsubheading

This kind of heading gets an h4.  It's not in the TOC, but it can be linked to.

## Two &amp; Three

"""

DOC_WITH_METADATA = cStringIO.StringIO("""
- repo-url: doc/README.md

Title
=====

## One
""")

_HTML_1 = '''
<p>dummy
</p>

<div id="toc">
</div>

<h2>One <a href="/">link</a></h2>

hello one.

<h3>subheading <code>backticks</code></h3>

<h3>one &amp; two</h3>

<h2 id="explicit">Two</h2>

'''


def _LineNum(s, pos):
    # type: (str, int) -> int
    return s.count('\n', 0, pos) + 1


class RenderTest(unittest.TestCase):

    def testRender(self):
        # type: () -> None
        opts, _ = cmark.Options().parse_args([])

        out_file = cStringIO.StringIO()
        cmark.Render(opts, {}, SIMPLE_DOC, out_file)
        self.assertEqual(M('''
            <p>hi</p>
            '''), out_file.getvalue())

        out_file = cStringIO.StringIO()
        cmark.Render(opts, {}, TOC_DOC, out_file)
        print(out_file.getvalue())

    def testNewRender(self):
        # type: () -> None
        # New style of doc

        new_flags = ['--toc-tag', 'h2', '--toc-tag', 'h3']
        opts, _ = cmark.Options().parse_args(new_flags)

        in_file = cStringIO.StringIO(NEW_DOC)
        out_file = cStringIO.StringIO()
        cmark.Render(opts, {}, in_file, out_file)

        h = out_file.getvalue()
        self.assert_('<div class="toclevel1"><a href="#one">' in h, h)

    def testTocLabelWithLink(self):
        # type: () -> None
        """A link in a heading would be nested in the TOC link, so it's dropped."""
        opts, _ = cmark.Options().parse_args(['--toc-tag', 'h2'])

        doc = M('''
            <div id="toc">
            </div>

            ## One [link](/) <code>x</code>
            ''')
        out_file = cStringIO.StringIO()
        cmark.Render(opts, {}, cStringIO.StringIO(doc), out_file)

        h = out_file.getvalue()
        self.assert_(
            '<div class="toclevel1"><a href="#one-link-x">'
            'One link <code>x</code></a></div>' in h, h)
        # The heading itself keeps its link
        self.assert_('<h2>One <a href="/">link</a> <code>x</code></h2>' in h,
                     h)

    def testTocLink(self):
        # type: () -> None
        opts, _ = cmark.Options().parse_args([])

        # No TOC, and no <a name> anchors
        out_file = cStringIO.StringIO()
        cmark.Render(opts, {},
                     cStringIO.StringIO(NEW_DOC),
                     out_file,
                     insert_toc=False)
        h = out_file.getvalue()
        self.assert_(
            M('''
            <div id="toc">
            </div>
            ''') in h, h)
        self.assert_('<a name=' not in h, h)

        # A link in place of the TOC
        out_file = cStringIO.StringIO()
        cmark.Render(opts, {},
                     cStringIO.StringIO(NEW_DOC),
                     out_file,
                     insert_toc=False,
                     toc_link='a&b.md.html')
        h = out_file.getvalue()
        self.assert_(
            M('''
            <div id="toc">
            <div id="toctitle"><a href="a&amp;b.md.html">Table of Contents</a></div>
            </div>
            ''') in h, h)
        self.assert_('<a name=' not in h, h)

    def testNewPrettyHref(self):
        # type: () -> None
        # New style of doc

        new_flags = ['--toc-tag', 'h2', '--toc-tag', 'h3', '--toc-pretty-href']
        opts, _ = cmark.Options().parse_args(new_flags)

        in_file = cStringIO.StringIO(NEW_DOC)
        out_file = cStringIO.StringIO()
        cmark.Render(opts, {}, in_file, out_file)
        h = out_file.getvalue()
        self.assert_('<a name="subsubheading">' in h, h)

        self.assert_('<div class="toclevel1"><a href="#one">' in h, h)
        print(h)

    def testFindHeadings(self):
        # type: () -> None
        headings, toc_pos, dense_toc_pos = cmark.FindHeadings(_HTML_1)
        self.assertEqual(5, _LineNum(_HTML_1, toc_pos))
        self.assertEqual(-1, dense_toc_pos)

        self.assertEqual(4, len(headings))
        self.assertEqual([8, 12, 14, 16],
                         [_LineNum(_HTML_1, h.start_pos) for h in headings])

        h = headings[0]
        self.assertEqual('h2', h.tag)
        self.assertEqual(None, h.css_id)
        # nested <a> tags are omitted!
        self.assertEqual('One link', ''.join(h.html_parts))
        self.assertEqual('One link', ''.join(h.text_parts))

        h = headings[1]
        self.assertEqual('h3', h.tag)
        self.assertEqual(None, h.css_id)
        self.assertEqual('subheading <code>backticks</code>',
                         ''.join(h.html_parts))
        self.assertEqual('subheading backticks', ''.join(h.text_parts))

        h = headings[2]
        self.assertEqual('h3', h.tag)
        self.assertEqual(None, h.css_id)
        self.assertEqual('one &amp; two', ''.join(h.html_parts))
        self.assertEqual('one  two', ''.join(h.text_parts))

        h = headings[3]
        self.assertEqual('h2', h.tag)
        self.assertEqual('explicit', h.css_id)
        self.assertEqual('Two', ''.join(h.html_parts))
        self.assertEqual('Two', ''.join(h.text_parts))

    def testFindHeadingsPositions(self):
        # type: () -> None
        """Two headings on one line, and attributes after the tag name."""
        s = '<h2 class="x">A</h2><h3>B</h3>'
        headings, _, _ = cmark.FindHeadings(s)
        self.assertEqual([0, 20], [h.start_pos for h in headings])
        self.assertEqual([3, 23], [h.name_pos for h in headings])

    def testFindHeadingsAttrs(self):
        # type: () -> None
        """Tags in headings are kept as written, and as str, not unicode."""
        headings, _, _ = cmark.FindHeadings(
            '<h2>Badge <img src="b.svg?x=1&amp;y=2" alt="&lt;b&gt;" /></h2>')

        h = ''.join(headings[0].html_parts)
        self.assertEqual(str, type(h))
        self.assertEqual(
            'Badge <img src="b.svg?x=1&amp;y=2" alt="&lt;b&gt;" />', h)

    def testFindHeadingsDense(self):
        # type: () -> None
        html = _HTML_1.replace('"toc"', '"dense-toc"')
        headings, toc_pos, dense_toc_pos = cmark.FindHeadings(html)

        self.assertEqual(-1, toc_pos)
        self.assertEqual(5, _LineNum(html, dense_toc_pos))

        anchor_positions = [h.start_pos for h in headings]
        insertions = cmark._MakeTocInsertionsDense(
            headings, anchor_positions,
            cmark._NextLineStart(html, dense_toc_pos), True)
        pprint(insertions)

    def testRemovePStrip(self):
        # type: () -> None
        h = M('''
        <div style="color: red">
        <p><pstrip>Some <em>text</em></pstrip></p>
        </div>
        <p>A normal paragraph</p>
        <p><pstrip>unclosed
        ''')
        self.assertEqual(
            M('''
        <div style="color: red">
        Some <em>text</em>
        </div>
        <p>A normal paragraph</p>
        unclosed
        '''), cmark.RemovePStrip(h))

    def testLineStart(self):
        # type: () -> None
        s = M('''
            ab
            cd
            ''')
        self.assertEqual(0, cmark._LineStart(s, 0))
        self.assertEqual(0, cmark._LineStart(s, 2))  # the newline
        self.assertEqual(3, cmark._LineStart(s, 4))

        self.assertEqual(3, cmark._NextLineStart(s, 0))
        self.assertEqual(6, cmark._NextLineStart(s, 4))
        self.assertEqual(2, cmark._NextLineStart('ab', 0))  # no newline

    def testApplyInsertions(self):
        # type: () -> None
        out_file = cStringIO.StringIO()
        # Out of order, and two at the same position
        insertions = [(4, 'TOC '), (0, 'A '), (4, 'B ')]
        cmark._ApplyInsertions('one two', insertions, out_file)
        self.assertEqual('A one TOC B two', out_file.getvalue())


def InitCMark():
    import ctypes

    # Geez find_library returns the filename and not the path?  Just hardcode it as
    # a workaround.
    # https://bugs.python.org/issue21042

    #from ctypes.util import find_library
    #libname = find_library("cmark")
    #assert libname, "cmark not found"

    # There's some ongoing discussion about how to deal with the same in Nix.
    # I think normally you'd just patch/substitute this path during the Nix build.
    # See note in shell.nix
    this_dir = os.path.abspath(os.path.dirname(sys.argv[0]))

    cmark1 = os.environ.get('_NIX_SHELL_LIBCMARK')
    cmark2 = os.path.join(this_dir, '../../oil_DEPS/libcmark.so')
    cmark3 = os.path.join(cmark.NEW_CMARK_WEDGE_DIR,
                          'lib/libcmark.so')  # a symlink
    cmark4 = os.path.join(cmark.OLD_CMARK_WEDGE_DIR,
                          'lib/libcmark.so')  # a symlink

    if cmark1 is not None and os.path.exists(cmark1):
        libname = cmark1
    elif os.path.exists(cmark2):
        libname = cmark2
    elif os.path.exists(cmark3):
        libname = cmark3
    elif os.path.exists(cmark4):
        libname = cmark4
    else:
        raise AssertionError("Couldn't find libcmark.so")

    cmark_dll = ctypes.CDLL(libname)

    markdown = cmark_dll.cmark_markdown_to_html
    markdown.restype = ctypes.c_char_p
    markdown.argtypes = [ctypes.c_char_p, ctypes.c_long, ctypes.c_long]
    return markdown


# Version 0.29.0 disallowed raw HTML by default!
CMARK_OPT_UNSAFE = (1 << 17)


def md2html(md):
    # type: (str) -> str
    markdown = InitCMark()

    if sys.version_info.major == 2:
        md_bytes = md
    else:
        md_bytes = md.encode('utf-8')

    md_len = len(md)
    html = markdown(md_bytes, md_len, CMARK_OPT_UNSAFE)

    if sys.version_info.major == 2:
        return html
    else:
        return html.decode('utf-8')


class CompareTest(unittest.TestCase):
    """Test that the child process behaves like the shared library"""

    def OLD_testChildProcess(self):
        # OK it adds a newline
        md = '*hi*'
        h = md2html(md)
        print(repr(h))

        h2 = cmark.cmark_bin(md)
        print(repr(h2))

        self.assertEqual(h, h2)

    def OLD_testHtml(self):
        md2 = '*hi* <script>alert("hi");</script>'
        h = md2html(md2)
        print(repr(h))

        # OK this omits the HTML, which we need
        h2 = cmark.cmark_bin(md2)
        print(repr(h2))

        self.assertEqual(h, h2)


if __name__ == '__main__':
    unittest.main()
