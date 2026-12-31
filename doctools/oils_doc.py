#!/usr/bin/env python2
"""oils_doc.py: HTML processing for Oil documentation.

Plugins:
  ExpandLinks expands $xref, etc.
  PygmentsPlugin -- for ```python, ```sh, ```c, etc.
  HelpTopicsPlugin -- for help-index.html

  ShPromptPlugin -- understands $ echo hi, but doesn't run anything
  ShSession -- runs shell snippets and caches the output
"""
from __future__ import print_function

from _devbuild.gen.htm8_asdl import h8_id

import cgi
try:
    from cStringIO import StringIO
except ImportError:
    # for python3
    from io import StringIO  # type: ignore
import re
import sys

from typing import Iterator, Any, Dict, List, Optional, IO

from data_lang import htm8
#from doctools.util import log

try:
    import pygments  # type: ignore
except ImportError:
    pygments = None


class _Abbrev(object):

    def __init__(self, fmt):
        # type: (str) -> None
        self.fmt = fmt

    def __call__(self, value):
        # type: (str) -> str
        return self.fmt % {'value': value}


_ABBREVIATIONS = {
    'xref':
    _Abbrev('/cross-ref.html?tag=%(value)s#%(value)s'),

    # alias for osh-help, for backward compatibility
    # to link to the same version

    # OBSOLETE
    # TODO: Remove all of these broken links!
    'help':
    _Abbrev('osh-help.html?topic=%(value)s#%(value)s'),
    'osh-help':
    _Abbrev('osh-help.html?topic=%(value)s#%(value)s'),
    'oil-help':
    _Abbrev('oil-help.html?topic=%(value)s#%(value)s'),
    'osh-help-latest':
    _Abbrev(
        '//oilshell.org/release/latest/doc/osh-help.html?topic=%(value)s#%(value)s'
    ),
    'oil-help-latest':
    _Abbrev(
        '//oilshell.org/release/latest/doc/oil-help.html?topic=%(value)s#%(value)s'
    ),

    # New style: one for every chapter?
    # Problem: can't use relative links here, because some are from doc/ref, and
    # some are from doc
    'chap-type-method':
    _Abbrev('chap-type-method.html?topic=%(value)s#%(value)s'),
    'chap-plugin':
    _Abbrev('chap-plugin.html?topic=%(value)s#%(value)s'),
    'chap-builtin-cmd':
    _Abbrev('chap-builtin-cmd.html?topic=%(value)s#%(value)s'),

    # old
    'oil-doc':
    _Abbrev('//www.oilshell.org/release/latest/doc/%(value)s'),
    # new
    'oils-doc':
    _Abbrev('//oils.pub/release/latest/doc/%(value)s'),

    # old AND new
    'blog-tag':
    _Abbrev('/blog/tags.html?tag=%(value)s#%(value)s'),

    # For linkins from oils.pub -> oilshell.org
    'oilshell-blog-tag':
    _Abbrev('https://www.oilshell.org/blog/tags.html?tag=%(value)s#%(value)s'),

    # old
    'oil-commit':
    _Abbrev('https://github.com/oilshell/oil/commit/%(value)s'),
    # new
    'oils-commit':
    _Abbrev('https://github.com/oils-for-unix/oils/commit/%(value)s'),

    # old
    'oil-src':
    _Abbrev('https://github.com/oilshell/oil/blob/master/%(value)s'),
    # new
    'oils-src':
    _Abbrev('https://github.com/oils-for-unix/oils/blob/master/%(value)s'),

    # old
    'blog-code-src':
    _Abbrev('https://github.com/oilshell/blog-code/blob/master/%(value)s'),
    'issue':
    _Abbrev('https://github.com/oilshell/oil/issues/%(value)s'),
    'wiki':
    _Abbrev('https://github.com/oilshell/oil/wiki/%(value)s'),

    # new
    'oils-blog-code-src':
    _Abbrev(
        'https://github.com/oils-for-unix/blog-code/blob/master/%(value)s'),
    'oils-issue':
    _Abbrev('https://github.com/oils-for-unix/oils/issues/%(value)s'),
    'oils-wiki':
    _Abbrev('https://github.com/oils-for-unix/oils/wiki/%(value)s'),
}

# $xref:foo
_SHORTCUT_RE = re.compile(r'\$ ([a-z\-]+) (?: : (\S+))?', re.VERBOSE)


def ExpandLinks(s):
    # type: (str) -> str
    """Expand $xref:bash and so forth."""
    f = StringIO()
    out = htm8.Output(s, f)
    lx = htm8.Lexer(s)

    while True:
        tok_id, end_pos = lx.Read()
        if tok_id == h8_id.EndOfStream:
            break
        if tok_id == h8_id.Invalid:
            raise htm8.LexError('ExpandLinks() got invalid token', s, end_pos)

        if tok_id != h8_id.StartTag or not lx.TagNameEquals('a'):
            continue
        open_tag_right = end_pos

        href_start, href_end = lx.AttrValueSpan('href')
        if href_start == -1:
            continue

        m = _SHORTCUT_RE.match(s[href_start:href_end])
        if not m:
            continue

        abbrev_name, arg = m.groups()
        if not arg:  # [bash]($xref) uses the link text
            close_tag_left, _ = lx.ReadUntilEndTag('a')
            arg = s[open_tag_right:close_tag_left]

        # Hack to so we can write [Wiki Page]($wiki) and have the
        # link look like /Wiki-Page/
        if abbrev_name == 'wiki':
            arg = arg.replace(' ', '-')

        func = _ABBREVIATIONS.get(abbrev_name)
        if not func:
            raise RuntimeError('Invalid abbreviation %r' % abbrev_name)
        new = func(arg)

        out.PrintUntil(href_start)
        out.Print(cgi.escape(new))
        out.SkipTo(href_end)

    out.PrintTheRest()

    return f.getvalue()


class _Plugin(object):
    """
    A plugin for HighlightCode(), which modifies <pre><code> ... </code></pre>
    """

    def __init__(self, s, start_pos, end_pos):
        # type: (str, int, int) -> None
        self.s = s
        self.start_pos = start_pos
        self.end_pos = end_pos

    def PrintHighlighted(self, out):
        # type: (htm8.Output) -> None
        raise NotImplementedError()


# Optional newline at end
_LINE_RE = re.compile(r'(.*) \n?', re.VERBOSE)

_PROMPT_LINE_RE = re.compile(
    r'''
(\S* \$)[ ]       # flush-left non-whitespace, then dollar and space is a prompt
(.*?)             # arbitrary text
(?:               # don't highlight tab completion
  (&lt;TAB&gt;)   # it's HTML escaped!!!
  .*?
)?
(?:
  [ ][ ]([#] .*)  # optionally: two spaces then a comment
)?
$
''', re.VERBOSE)

_EOL_COMMENT_RE = re.compile(
    r'''
.*?             # arbitrary text
[ ][ ]([#] .*)  # two spaces then a comment
$
''', re.VERBOSE)

_COMMENT_LINE_RE = re.compile(r'#.*')


def Lines(s, start_pos, end_pos):
    # type: (str, int, int) -> Iterator[int]
    """Yields positions in s that end a line."""
    pos = start_pos
    while pos < end_pos:
        m = _LINE_RE.match(s, pos, end_pos)
        if not m:
            raise RuntimeError("Should have matched a line")
        line_end = m.end(0)

        yield line_end

        pos = line_end


class ShPromptPlugin(_Plugin):
    """Highlight shell prompts."""

    def PrintHighlighted(self, out):
        # type: (htm8.Output) -> None
        pos = self.start_pos
        for line_end in Lines(self.s, self.start_pos, self.end_pos):

            m = _COMMENT_LINE_RE.match(self.s, pos, line_end)
            if m:
                out.PrintUntil(m.start(0))
                out.Print('<span class="sh-comment">')
                out.PrintUntil(m.end(0))
                out.Print('</span>')
            else:
                m = _PROMPT_LINE_RE.match(self.s, pos, line_end)
                if m:
                    #log('MATCH %r', m.groups())

                    out.PrintUntil(m.start(1))
                    out.Print('<span class="sh-prompt">')
                    out.PrintUntil(m.end(1))
                    out.Print('</span>')

                    out.PrintUntil(m.start(2))
                    out.Print('<span class="sh-command">')
                    out.PrintUntil(m.end(2))
                    out.Print('</span>')

                    if m.group(3):
                        out.PrintUntil(m.start(3))
                        out.Print('<span class="sh-tab-complete">')
                        out.PrintUntil(m.end(3))
                        out.Print('</span>')

                    if m.group(4):
                        out.PrintUntil(m.start(4))
                        out.Print('<span class="sh-comment">')
                        out.PrintUntil(m.end(4))
                        out.Print('</span>')
                else:
                    m = _EOL_COMMENT_RE.match(self.s, pos, line_end)
                    if m:
                        out.PrintUntil(m.start(1))
                        out.Print('<span class="sh-comment">')
                        out.PrintUntil(m.end(1))
                        out.Print('</span>')

            out.PrintUntil(line_end)

            pos = line_end


class HelpTopicsPlugin(_Plugin):
    """Highlight blocks of doc/ref/toc-*.md."""

    def __init__(self, s, start_pos, end_pos, chapter, linkify_stop_col,
                 debug_lines):
        # type: (str, int, int, str, int, List[Dict[str, Any]]) -> None
        """
        Args:
          debug_lines: we append info about each line, for ref_check.py
        """
        _Plugin.__init__(self, s, start_pos, end_pos)
        self.chapter = chapter
        self.linkify_stop_col = linkify_stop_col
        self.debug_lines = debug_lines

    def PrintHighlighted(self, out):
        # type: (htm8.Output) -> None
        from doctools import help_gen

        r = help_gen.TopicHtmlRenderer(self.chapter, self.debug_lines,
                                       self.linkify_stop_col)

        pos = self.start_pos
        for line_end in Lines(self.s, self.start_pos, self.end_pos):
            # NOTE: IndexLineToHtml accepts an HTML ESCAPED line.  It's valid to just
            # add tags and leave everything alone.
            line = self.s[pos:line_end]

            html_line = r.Render(line)

            if html_line is not None:
                out.PrintUntil(pos)
                out.Print(html_line)
                out.SkipTo(line_end)

            pos = line_end


class PygmentsPlugin(_Plugin):

    def __init__(self, s, start_pos, end_pos, lang):
        # type: (str, int, int, str) -> None
        _Plugin.__init__(self, s, start_pos, end_pos)
        self.lang = lang

    def PrintHighlighted(self, out):
        # type: (htm8.Output) -> None

        # unescape before passing to pygments, which will escape
        code = htm8.ToText(self.s, self.start_pos, self.end_pos)

        # 2026-12-28 fix: Explicit imports needed
        from pygments import lexers
        from pygments import formatters

        lexer = lexers.get_lexer_by_name(self.lang)
        formatter = formatters.HtmlFormatter()

        highlighted = pygments.highlight(code, lexer, formatter)
        out.Print(highlighted)


class PreBlock(object):
    """A <pre> block, which usually has <code> in it.

    Positions:

        <pre><code class="language-sh">echo hi</code></pre>
        ^    ^                         ^      ^            ^
        |    inner_start      code_start      code_end     pre_end
        pre_start
    """

    def __init__(self, pre_start, inner_start):
        # type: (int, int) -> None
        self.pre_start = pre_start  # the < of <pre>
        self.inner_start = inner_start  # right after <pre>
        self.pre_end = -1  # right after </pre>

        # If <pre> is immediately followed by <code>
        self.code_start = -1  # right after <code>
        self.code_end = -1  # the < of </code>
        self.css_class = None  # type: Optional[str]  # <code class="...">

        # Is it exactly <pre><code>...</code></pre>?
        self.only_code = False


def FindPreBlocks(s):
    # type: (str) -> List[PreBlock]
    """Find <pre> blocks, and the <code> blocks right inside them."""
    blocks = []  # type: List[PreBlock]
    lx = htm8.Lexer(s)

    pos = 0
    while True:
        tok_id, end_pos = lx.Read()
        if tok_id == h8_id.EndOfStream:
            break
        if tok_id == h8_id.Invalid:
            raise htm8.LexError('FindPreBlocks() got invalid token', s, pos)

        if tok_id == h8_id.StartTag and lx.TagNameEquals('pre'):
            b = PreBlock(pos, end_pos)
            pos = end_pos

            tok_id, end_pos = lx.Read()
            if tok_id == h8_id.Invalid:
                raise htm8.LexError('FindPreBlocks() got invalid token', s,
                                    pos)

            if tok_id == h8_id.StartTag and lx.TagNameEquals('code'):
                b.css_class = lx.GetAttrRaw('class')
                b.code_start = end_pos
                b.code_end, pos = lx.ReadUntilEndTag('code')

                tok_id, end_pos = lx.Read()
                b.only_code = (tok_id == h8_id.EndTag and
                               lx.TagNameEquals('pre'))

            if not (tok_id == h8_id.EndTag and lx.TagNameEquals('pre')):
                _, end_pos = lx.ReadUntilEndTag('pre')
            b.pre_end = end_pos

            blocks.append(b)

        pos = end_pos

    return blocks


def SimpleHighlightCode(s):
    # type: (str) -> str
    """Simple highlighting for test/shell-vs-shell.sh."""

    f = StringIO()
    out = htm8.Output(s, f)

    for b in FindPreBlocks(s):
        out.PrintUntil(b.inner_start)

        # Using ShPromptPlugin because it does the comment highlighting we want!
        plugin = ShPromptPlugin(s, b.pre_start, b.pre_end)
        plugin.PrintHighlighted(out)

        out.SkipTo(b.pre_end)

    out.PrintTheRest()

    return f.getvalue()


CSS_CLASS_RE = re.compile(
    r'''
   language-chapter-links-
   ([a-z0-9-]+)        # chapter name
   (?:_(\d+))?      # optional linkify_stop_col
   ''', re.VERBOSE)


def HighlightCode(s, default_highlighter, debug_out=None):
    # type: (str, Optional[str], Optional[List[Dict[str, Any]]]) -> str
    """
    Algorithm:
    1. Collect what's inside <pre><code> ...
    2. Then read lines with ShPromptPlugin.
    3. If the line looks like a shell prompt and command, highlight them with
       <span>
    """
    if debug_out is None:
        debug_out = []

    f = StringIO()
    out = htm8.Output(s, f)

    for b in FindPreBlocks(s):
        if b.code_start == -1:  # <pre> without <code>
            continue

        css_class = b.css_class

        if css_class is None:
            if default_highlighter is None:
                continue
            # oil-sh for compatibility
            if default_highlighter not in ('sh-prompt', 'oils-sh', 'oil-sh'):
                raise RuntimeError('Unknown default highlighter %r' %
                                   default_highlighter)
            # Using ShPromptPlugin because it does the comment highlighting
            # we want!
            plugin = ShPromptPlugin(s, b.code_start,
                                    b.code_end)  # type: _Plugin

        elif not css_class.startswith('language'):
            continue

        elif css_class in ('language-none', 'language-ysh'):
            # Allow ```none.  TODO: Write a YSH syntax highlighter.
            continue

        elif css_class in ('language-sh-prompt', 'language-oil-sh',
                           'language-oils-sh'):
            plugin = ShPromptPlugin(s, b.code_start, b.code_end)

        elif css_class.startswith('language-chapter-links-'):
            m = CSS_CLASS_RE.match(css_class)
            assert m is not None, css_class

            chapter, num_str = m.groups()
            if num_str is not None:
                linkify_stop_col = int(num_str)
            else:
                linkify_stop_col = -1

            # e.g. these are links to cmd-lang within a block in toc-ysh
            debug_lines = []  # type: List[Dict[str, Any]]
            debug_out.append({'to_chap': chapter, 'lines': debug_lines})

            plugin = HelpTopicsPlugin(s, b.code_start, b.code_end, chapter,
                                      linkify_stop_col, debug_lines)

        else:  # language-*: Use Pygments
            if pygments is None:
                continue

            # We REMOVE the original <pre><code> because Pygments gives you a
            # <pre> already
            assert b.only_code, s[b.pre_start:b.pre_end]

            lang = css_class[len('language-'):]
            out.PrintUntil(b.pre_start)
            PygmentsPlugin(s, b.code_start, b.code_end,
                           lang).PrintHighlighted(out)
            out.SkipTo(b.pre_end)
            out.Print('<!-- done pygments -->\n')
            continue

        # Here we KEEP the original <pre><code>, and replace what's inside
        out.PrintUntil(b.code_start)
        plugin.PrintHighlighted(out)
        out.SkipTo(b.code_end)

    out.PrintTheRest()

    return f.getvalue()


def ExtractCode(s, f):
    # type: (str, IO[str]) -> None
    """Print code blocks to a plain text file.

    So we can at least validate the syntax.  We decode &amp; -> & etc.
    """
    block_num = 0
    for b in FindPreBlocks(s):
        # Skip code blocks that look like ```foo
        # Usually we use 'oil-sh' as the default_highlighter, and all those
        # code blocks should be extracted.  TODO: maybe this should be
        # oil-language?
        if b.code_start == -1 or b.css_class is not None:
            continue

        f.write('# block %d\n' % block_num)
        f.write(htm8.ToText(s, b.code_start, b.code_end))
        f.write('\n')
        block_num += 1


class ShellSession(object):
    """
    TODO: Pass this to HighlightCode as a plugin

    $ x=one
    $ echo $x
    $ echo two

    Becomes

    $ x=one
    $ echo $x
    one
    $ echo two
    two

    And then you will have
    blog/2019/12/_shell_session/
      $hash1-stdout.txt
      $hash2-stdout.txt

    It hashes the command with md5 and then brings it back.
    If the file already exists then it doesn't run it again.
    You can delete the file to redo it.

    TODO: write a loop that reads one line at a time, writes, it, then reads
    output from bash.
    Use the Lines iterator to get lines.
    For extra credit, you can solve the PS2 problem?  That's easily done with
    Oil's parser.
    """

    def __init__(self, shell_exe, cache_dir):
        # type: (str, str) -> None
        """
        Args:
          shell_exe: sh, bash, osh, or oil.  Use the one in the $PATH by default.
          cache_dir: ~/git/oilshell/oilshell.org/blog/2019/12/session/
        """
        self.shell_exe = shell_exe
        self.cache_dir = cache_dir

    def PrintHighlighted(self, s, start_pos, end_pos, out):
        # type: (str, int, int, htm8.Output) -> None
        """
        Args:
          s: an HTML string.
        """
        pass


def main(argv):
    # type: (List[str]) -> None
    action = argv[1]

    if action == 'highlight':
        # for test/shell-vs-shell.sh

        html = sys.stdin.read()
        out = SimpleHighlightCode(html)
        print(out)

    else:
        raise RuntimeError('Invalid action %r' % action)


if __name__ == '__main__':
    main(sys.argv)
