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

from typing import Iterator, Any, List, Optional, IO

from data_lang import htm8
#from doctools.util import log
from doctools import html_old

try:
    import pygments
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

    tag_lexer = html_old.TagLexer(s)

    pos = 0

    it = html_old.ValidTokens(s)
    while True:
        try:
            tok_id, end_pos = next(it)
        except StopIteration:
            break

        if tok_id == h8_id.StartTag:

            tag_lexer.Reset(pos, end_pos)
            if tag_lexer.GetTagName() == 'a':
                open_tag_right = end_pos

                href_start, href_end = tag_lexer.GetSpanForAttrValue('href')
                if href_start == -1:
                    continue

                href_raw = s[href_start:href_end]

                new = None
                m = _SHORTCUT_RE.match(href_raw)
                if m:
                    abbrev_name, arg = m.groups()
                    if not arg:
                        close_tag_left, _ = html_old.ReadUntilEndTag(
                            it, tag_lexer, 'a')
                        arg = s[open_tag_right:close_tag_left]

                    # Hack to so we can write [Wiki Page]($wiki) and have the
                    # link look like /Wiki-Page/
                    if abbrev_name == 'wiki':
                        arg = arg.replace(' ', '-')

                    func = _ABBREVIATIONS.get(abbrev_name)
                    if not func:
                        raise RuntimeError('Invalid abbreviation %r' %
                                           abbrev_name)
                    new = func(arg)

                if new is not None:
                    out.PrintUntil(href_start)
                    f.write(cgi.escape(new))
                    out.SkipTo(href_end)

        pos = end_pos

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

    def __init__(self, s, start_pos, end_pos, chapter, linkify_stop_col):
        _Plugin.__init__(self, s, start_pos, end_pos)
        self.chapter = chapter
        self.linkify_stop_col = linkify_stop_col

    def PrintHighlighted(self, out):
        # type: (htm8.Output) -> None
        from doctools import help_gen

        debug_out = []
        r = help_gen.TopicHtmlRenderer(self.chapter, debug_out,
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

        return debug_out


class PygmentsPlugin(_Plugin):

    def __init__(self, s, start_pos, end_pos, lang):
        _Plugin.__init__(self, s, start_pos, end_pos)
        self.lang = lang

    def PrintHighlighted(self, out):
        # type: (htm8.Output) -> None

        # unescape before passing to pygments, which will escape
        code = html_old.ToText(self.s, self.start_pos, self.end_pos)

        # 2026-12-28 fix: Explicit imports needed
        from pygments import lexers
        from pygments import formatters

        lexer = lexers.get_lexer_by_name(self.lang)
        formatter = formatters.HtmlFormatter()

        highlighted = pygments.highlight(code, lexer, formatter)
        out.Print(highlighted)


def SimpleHighlightCode(s):
    # type: (str) -> str
    """Simple highlighting for test/shell-vs-shell.sh."""

    f = StringIO()
    out = htm8.Output(s, f)

    tag_lexer = html_old.TagLexer(s)

    pos = 0

    it = html_old.ValidTokens(s)

    while True:
        try:
            tok_id, end_pos = next(it)
        except StopIteration:
            break

        if tok_id == h8_id.StartTag:

            tag_lexer.Reset(pos, end_pos)
            if tag_lexer.GetTagName() == 'pre':
                pre_start_pos = pos
                pre_end_pos = end_pos

                slash_pre_right, slash_pre_right = \
                    html_old.ReadUntilEndTag(it, tag_lexer, 'pre')

                out.PrintUntil(pre_end_pos)

                # Using ShPromptPlugin because it does the comment highlighting we want!
                plugin = ShPromptPlugin(s, pre_start_pos, slash_pre_right)
                plugin.PrintHighlighted(out)

                out.SkipTo(slash_pre_right)

        pos = end_pos

    out.PrintTheRest()

    return f.getvalue()


CSS_CLASS_RE = re.compile(
    r'''
   language-chapter-links-
   ([a-z0-9-]+)        # chapter name
   (?:_(\d+))?      # optional linkify_stop_col
   ''', re.VERBOSE)


def HighlightCode(s, default_highlighter, debug_out=None):
    # type: (str, Optional[Any], Optional[List]) -> str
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

    tag_lexer = html_old.TagLexer(s)

    pos = 0

    it = html_old.ValidTokens(s)

    while True:
        try:
            tok_id, end_pos = next(it)
        except StopIteration:
            break

        if tok_id == h8_id.StartTag:

            tag_lexer.Reset(pos, end_pos)
            if tag_lexer.GetTagName() == 'pre':
                pre_start_pos = pos
                pos = end_pos

                try:
                    tok_id, end_pos = next(it)
                except StopIteration:
                    break

                tag_lexer.Reset(pos, end_pos)
                if (tok_id == h8_id.StartTag and
                        tag_lexer.GetTagName() == 'code'):

                    css_class = tag_lexer.GetAttrRaw('class')
                    code_start_pos = end_pos

                    if css_class is None:
                        slash_code_left, slash_code_right = \
                            html_old.ReadUntilEndTag(it, tag_lexer, 'code')

                        if default_highlighter is not None:
                            # TODO: Refactor this to remove duplication with
                            # language-{sh-prompt,oil-sh} below

                            # oil-sh for compatibility
                            if default_highlighter in ('sh-prompt', 'oils-sh',
                                                       'oil-sh'):
                                out.PrintUntil(code_start_pos)

                                # Using ShPromptPlugin because it does the comment highlighting
                                # we want!
                                plugin = ShPromptPlugin(
                                    s, code_start_pos, slash_code_left)
                                plugin.PrintHighlighted(out)

                                out.SkipTo(slash_code_left)
                            else:
                                raise RuntimeError(
                                    'Unknown default highlighter %r' %
                                    default_highlighter)

                    elif css_class.startswith('language'):
                        slash_code_left, slash_code_right = \
                            html_old.ReadUntilEndTag(it, tag_lexer, 'code')

                        if css_class == 'language-none':
                            # Allow ```none
                            pass

                        elif css_class in ('language-sh-prompt',
                                           'language-oil-sh',
                                           'language-oils-sh'):
                            # Here's we're KEEPING the original <pre><code>
                            # Print everything up to and including <pre><code language="...">
                            out.PrintUntil(code_start_pos)

                            plugin = ShPromptPlugin(s, code_start_pos,
                                                    slash_code_left)
                            plugin.PrintHighlighted(out)

                            out.SkipTo(slash_code_left)

                        elif css_class == 'language-ysh':
                            # TODO: Write an Oil syntax highlighter.
                            pass

                        elif css_class.startswith('language-chapter-links-'):
                            m = CSS_CLASS_RE.match(css_class)
                            assert m is not None, css_class

                            #log('%s GROUPS %s', css_class, m.groups())
                            chapter, num_str = m.groups()
                            if num_str is not None:
                                linkify_stop_col = int(num_str)
                            else:
                                linkify_stop_col = -1

                            out.PrintUntil(code_start_pos)

                            plugin = HelpTopicsPlugin(s, code_start_pos,
                                                      slash_code_left, chapter,
                                                      linkify_stop_col)

                            block_debug_info = plugin.PrintHighlighted(out)

                            # e.g. these are links to cmd-lang within a block in toc-ysh
                            chap_block = {
                                'to_chap': chapter,
                                'lines': block_debug_info
                            }
                            debug_out.append(chap_block)

                            out.SkipTo(slash_code_left)

                        else:  # language-*: Use Pygments
                            if pygments is None:
                                #log("Warning: Couldn't import pygments, so skipping syntax highlighting")
                                continue

                            # We REMOVE the original <pre><code> because
                            # Pygments gives you a <pre> already

                            # We just read closing </code>, and the next one
                            # should be </pre>.
                            try:
                                tok_id, end_pos = next(it)
                            except StopIteration:
                                break
                            tag_lexer.Reset(slash_code_right, end_pos)
                            assert tok_id == h8_id.EndTag, tok_id
                            assert (tag_lexer.GetTagName() == 'pre'
                                    ), tag_lexer.GetTagName()
                            slash_pre_right = end_pos

                            out.PrintUntil(pre_start_pos)

                            lang = css_class[len('language-'):]
                            plugin = PygmentsPlugin(s, code_start_pos,
                                                    slash_code_left, lang)
                            plugin.PrintHighlighted(out)

                            out.SkipTo(slash_pre_right)
                            f.write('<!-- done pygments -->\n')

        pos = end_pos

    out.PrintTheRest()

    return f.getvalue()


def ExtractCode(s, f):
    # type: (str, IO[str]) -> None
    """Print code blocks to a plain text file.

    So we can at least validate the syntax.

    Similar to the algorithm code above:

    1. Collect what's inside <pre><code> ...
    2. Decode &amp; -> &,e tc. and return it
    """
    out = htm8.Output(s, f)
    tag_lexer = html_old.TagLexer(s)

    block_num = 0
    pos = 0
    it = html_old.ValidTokens(s)

    while True:
        try:
            tok_id, end_pos = next(it)
        except StopIteration:
            break

        if tok_id == h8_id.StartTag:
            tag_lexer.Reset(pos, end_pos)
            if tag_lexer.GetTagName() == 'pre':
                pre_start_pos = pos
                pos = end_pos

                try:
                    tok_id, end_pos = next(it)
                except StopIteration:
                    break

                tag_lexer.Reset(pos, end_pos)
                if (tok_id == h8_id.StartTag and
                        tag_lexer.GetTagName() == 'code'):

                    css_class = tag_lexer.GetAttrRaw('class')
                    # Skip code blocks that look like ```foo
                    # Usually we use 'oil-sh' as the default_highlighter, and
                    # all those code blocks should be extracted.  TODO: maybe
                    # this should be oil-language?
                    if css_class is None:
                        code_start_pos = end_pos

                        out.SkipTo(code_start_pos)
                        out.Print('# block %d' % block_num)
                        out.Print('\n')

                        slash_code_left, slash_code_right = \
                            html_old.ReadUntilEndTag(it, tag_lexer, 'code')

                        text = html_old.ToText(s, code_start_pos,
                                               slash_code_left)
                        out.SkipTo(slash_code_left)

                        out.Print(text)
                        out.Print('\n')

                        block_num += 1

        pos = end_pos

    #out.PrintTheRest()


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
