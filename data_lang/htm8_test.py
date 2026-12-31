#!/usr/bin/env python2
from __future__ import print_function

from _devbuild.gen.htm8_asdl import h8_id, h8_id_t, h8_id_str, attr_value_e

import unittest

from typing import List, Tuple, Any

from data_lang import htm8
from doctools.util import log

with open('data_lang/testdata/hello.htm8') as f:
    TEST_HTML = f.read()


class FunctionsTest(unittest.TestCase):

    def testFindLineNum(self):
        # type: () -> None
        s = 'foo\n' * 3
        for pos in [1, 5, 10, 50]:  # out of bounds
            line_num = htm8._FindLineNum(s, pos)
            print(line_num)


class AttrTest(unittest.TestCase):
    """Attributes are lexed eagerly, by Lexer.Read()"""

    def _ReadTag(self, h, expected_tag=h8_id.StartTag, **kwargs):
        # type: (str, h8_id_t, Any) -> htm8.Lexer
        lx = htm8.Lexer(h, **kwargs)
        tok_id, end_pos = lx.Read()
        self.assertEqual(expected_tag, tok_id, h8_id_str(tok_id))
        return lx

    def testInvalid(self):
        # type: () -> None
        for h in [
                '<a !>',
                '<a foo=bar !>',
                '<a x="foo>',  # missing quote
                "<a x='foo>",
                '<a x=y"z">',
                '<a',
                '<a x',
                '<a x=',
                '<a!>',
                '<a\n!>',  # the catch-all rule matches newlines
                '<a x="foo',  # end of input in a quoted value
                "<a x='foo",
                '<a x=foo',
                '<a\x00>',  # NUL is the end, like frontend/match
                '<a x="\x00">',
        ]:
            self._ReadTag(h, expected_tag=h8_id.Invalid)

    def testGreaterThanInQuotes(self):
        # type: () -> None
        h = '<a href=">" title=\'x > y\'>z</a>'
        lx = self._ReadTag(h)
        self.assertEqual([('href', '>'), ('title', 'x > y')], lx.AllAttrsRaw())

        h = '<img alt="/>">'
        lx = self._ReadTag(h)
        self.assertEqual('/>', lx.GetAttrRaw('alt'))

    def testTrailingSlashInTag(self):
        # type: () -> None

        # Like HTML5: the value is / and it's not self-closing
        lx = self._ReadTag('<img src=/>')
        self.assertEqual('/', lx.GetAttrRaw('src'))
        lx = self._ReadTag('<img src=foo/>')
        self.assertEqual('foo/', lx.GetAttrRaw('src'))

        # Unless we disallow it
        self._ReadTag('<img src=/>',
                      expected_tag=h8_id.Invalid,
                      no_ambiguous_slash=True)
        self._ReadTag('<img src=foo/>',
                      expected_tag=h8_id.Invalid,
                      no_ambiguous_slash=True)

        # Not ambiguous
        for h in ['<img src=/ />', '<img src="/"/>', '<a href=/foo/bar />']:
            self._ReadTag(h,
                          expected_tag=h8_id.StartEndTag,
                          no_ambiguous_slash=True)
        lx = self._ReadTag('<a href=/foo/bar >', no_ambiguous_slash=True)
        self.assertEqual('/foo/bar', lx.GetAttrRaw('href'))

    def testValueSpan(self):
        # type: () -> None
        h = '<a class=x HREF="foo.html" missing empty=>'
        lx = self._ReadTag(h)
        self.assertEqual(4, lx.NumAttrs())

        # Names are case-insensitive
        start, end = lx.AttrValueSpan('href')
        self.assertEqual('foo.html', h[start:end])

        self.assertEqual((-1, -1), lx.AttrValueSpan('empty'))
        self.assertEqual((-1, -1), lx.AttrValueSpan('missing'))
        self.assertEqual((-1, -1), lx.AttrValueSpan('oops'))

        self.assertEqual('', lx.GetAttrRaw('empty'))
        self.assertEqual('', lx.GetAttrRaw('missing'))
        self.assertEqual(None, lx.GetAttrRaw('oops'))

    def testAttrsOfCurrentTag(self):
        # type: () -> None
        lx = htm8.Lexer('<a x=1><b/></a>')

        tok_id, _ = lx.Read()
        self.assertEqual([('x', '1')], lx.AllAttrsRaw())

        tok_id, _ = lx.Read()
        self.assertEqual(h8_id.StartEndTag, tok_id)
        self.assertEqual(0, lx.NumAttrs())

        tok_id, _ = lx.Read()
        self.assertEqual(h8_id.EndTag, tok_id)
        self.assertEqual(None, lx.GetAttrRaw('x'))

    def testGetAttrRaw(self):
        # type: () -> None
        lx = self._ReadTag('<a>')
        self.assertEqual(None, lx.GetAttrRaw('oops'))

        # <a novalue> is like <a novalue="">.  We don't distinguish them in this
        # API.
        # https://developer.mozilla.org/en-US/docs/Web/API/Element/hasAttribute
        lx = self._ReadTag('<a novalue>')
        self.assertEqual('', lx.GetAttrRaw('novalue'))

        # Any order
        lx = self._ReadTag('<a href="double quoted">')
        self.assertEqual(None, lx.GetAttrRaw('oops'))
        self.assertEqual('double quoted', lx.GetAttrRaw('href'))
        self.assertEqual(None, lx.GetAttrRaw('oops'))

        lx = self._ReadTag('<a href=foo class="bar">')
        self.assertEqual('bar', lx.GetAttrRaw('class'))

        lx = self._ReadTag('<a href=foo class="bar" />',
                           expected_tag=h8_id.StartEndTag)
        self.assertEqual('bar', lx.GetAttrRaw('class'))

        # Entities aren't decoded
        lx = self._ReadTag('<a href="?foo=1&amp;bar=2" />',
                           expected_tag=h8_id.StartEndTag)
        self.assertEqual('?foo=1&amp;bar=2', lx.GetAttrRaw('href'))

    def testAllAttrsRaw(self):
        # type: () -> None
        lx = self._ReadTag('<a href=foo class="bar" />',
                           expected_tag=h8_id.StartEndTag)
        self.assertEqual([('href', 'foo'), ('class', 'bar')], lx.AllAttrsRaw())

        lx = self._ReadTag('<button disabled>')
        self.assertEqual([('disabled', '')], lx.AllAttrsRaw())

        lx = self._ReadTag('<a>')
        self.assertEqual([], lx.AllAttrsRaw())

    def testAllAttrsRawSlice(self):
        # type: () -> None
        h = '<p double="" single=\'\' empty= value missing empty2=>'
        lx = self._ReadTag(h)
        self.assertEqual([
            ('double', ''),
            ('single', ''),
            ('empty', 'value'),
            ('missing', ''),
            ('empty2', ''),
        ], lx.AllAttrsRaw())

        h = '<a x=1  y = "2">'
        lx = self._ReadTag(h)
        self.assertEqual([
            (3, 4, 5, attr_value_e.Unquoted, 5, 6),
            (8, 9, 12, attr_value_e.DoubleQuoted, 13, 14),
        ], lx.AllAttrsRawSlice())

        h = '<p double="" single=\'\' empty= value missing empty2=>'
        lx = self._ReadTag(h)
        kinds = [t[3] for t in lx.AllAttrsRawSlice()]
        self.assertEqual([
            attr_value_e.DoubleQuoted,
            attr_value_e.SingleQuoted,
            attr_value_e.Unquoted,
            attr_value_e.Missing,
            attr_value_e.Empty,
        ], kinds)

class ReadUntilTest(unittest.TestCase):

    def testReadUntil(self):
        # type: () -> None
        h = '<p>x</p><code class="a">y &lt; z</code>'
        lx = htm8.Lexer(h)

        self.assertEqual((8, 24), lx.ReadUntilStartTag('code'))
        self.assertEqual('a', lx.GetAttrRaw('class'))  # on the tag

        self.assertEqual((32, 39), lx.ReadUntilEndTag('code'))
        self.assertEqual('y < z', htm8.ToText(h, 24, 32))

    def testFirstToken(self):
        # type: () -> None
        """The tag we look for can be the very next token, e.g. <code></code>"""
        h = '<pre><code></code></pre>'
        lx = htm8.Lexer(h)
        self.assertEqual((5, 11), lx.ReadUntilStartTag('code'))
        self.assertEqual((11, 18), lx.ReadUntilEndTag('code'))
        self.assertEqual((18, 24), lx.ReadUntilEndTag('pre'))

    def testNotFound(self):
        # type: () -> None
        lx = htm8.Lexer('<a>x</a>')
        try:
            lx.ReadUntilEndTag('b')
        except htm8.ParseError as e:
            print(e)
        else:
            self.fail('Expected ParseError')


class ToTextTest(unittest.TestCase):

    def testToText(self):
        # type: () -> None
        t = htm8.ToText('<b name="&amp;"> three &lt; four && five </b>')
        self.assertEqual(' three < four && five ', t)

        # Comments are removed too
        t = htm8.ToText('a<!-- c -->b &quot;&apos;')
        self.assertEqual('ab "\'', t)

        # A span
        self.assertEqual('one', htm8.ToText('<p>one</p>', 3, 6))

        # Char refs are decoded to UTF-8
        t = htm8.ToText('&#x3bc; &#955; &#x1f926;')
        self.assertEqual('\xce\xbc \xce\xbb \xf0\x9f\xa4\xa6', t)


def ValidTokenList(s, no_special_tags=False):
    # type: (str, bool) -> List[Tuple[h8_id_t, int]]
    """A wrapper that can be more easily translated to C++.  Doesn't use iterators."""

    start_pos = 0
    tokens = []
    lx = htm8.Lexer(s, no_special_tags=no_special_tags)
    while True:
        tok_id, end_pos = lx.Read()
        tokens.append((tok_id, end_pos))
        if tok_id == h8_id.EndOfStream:
            break
        if tok_id == h8_id.Invalid:
            raise htm8.LexError('ValidTokenList() got invalid token', s,
                                start_pos)
        start_pos = end_pos
    return tokens


def Lex(h, no_special_tags=False):
    # type: (str, bool) -> List[Tuple[int, int]]
    print(repr(h))
    tokens = ValidTokenList(h, no_special_tags=no_special_tags)
    start_pos = 0
    for tok_id, end_pos in tokens:
        frag = h[start_pos:end_pos]
        log('%d %s %r', end_pos, h8_id_str(tok_id), frag)
        start_pos = end_pos
    return tokens


class LexerTest(unittest.TestCase):

    # IndexLinker in devtools/make_help.py
    #  <pre> sections in doc/html_help.py
    # FindHeadings() in doctools/cmark.py

    def testPstrip(self):
        # type: () -> None
        """Remove anything like this.

        <p><pstrip> </pstrip></p>
        """
        pass

    def testCommentParse(self):
        # type: () -> None
        n = len(TEST_HTML)
        tokens = Lex(TEST_HTML)

    def testCommentParse2(self):
        # type: () -> None
        h = '''
        hi <!-- line 1
                line 2 --><br/>'''
        tokens = Lex(h)

        self.assertEqual(
            [
                (h8_id.RawData, 12),
                (h8_id.Comment, 50),  # <? err ?>
                (h8_id.StartEndTag, 55),
                (h8_id.EndOfStream, 55),
            ],
            tokens)

    def testProcessingInstruction(self):
        # type: () -> None
        # <?xml ?> header
        h = 'hi <? err ?>'
        tokens = Lex(h)

        self.assertEqual(
            [
                (h8_id.RawData, 3),
                (h8_id.Processing, 12),  # <? err ?>
                (h8_id.EndOfStream, 12),
            ],
            tokens)

    def testScriptStyle(self):
        # type: () -> None
        h = '''
        hi <script src=""> if (x < 1 && y > 2 ) { console.log(""); }
        </script>
        '''
        tokens = Lex(h)

        expected = [
            (h8_id.RawData, 12),
            (h8_id.StartTag, 27),  # <script>
            (h8_id.HtmlCData, 78),  # JavaScript code is HTML CData
            (h8_id.EndTag, 87),  # </script>
            (h8_id.RawData, 96),  # \n
            (h8_id.EndOfStream, 96),  # \n
        ]
        self.assertEqual(expected, tokens)

        # Test case matching
        tokens = Lex(h.replace('script', 'scrIPT'))
        self.assertEqual(expected, tokens)

    def testScriptStyleXml(self):
        # type: () -> None
        h = 'hi <script src=""> &lt; </script>'
        # XML mode
        tokens = Lex(h, no_special_tags=True)

        self.assertEqual(
            [
                (h8_id.RawData, 3),
                (h8_id.StartTag, 18),  # <script>
                (h8_id.RawData, 19),  # space
                (h8_id.CharEntity, 23),  # </script>
                (h8_id.RawData, 24),  # \n
                (h8_id.EndTag, 33),  # \n
                (h8_id.EndOfStream, 33),  # \n
            ],
            tokens)

    def testCData(self):
        # type: () -> None

        # from
        # /home/andy/src/languages/Python-3.11.5/Lib/test/xmltestdata/c14n-20/inC14N4.xml
        h = '<compute><![CDATA[value>"0" && value<"10" ?"valid":"error"]]></compute>'
        tokens = Lex(h)

        self.assertEqual([
            (h8_id.StartTag, 9),
            (h8_id.CData, 61),
            (h8_id.EndTag, 71),
            (h8_id.EndOfStream, 71),
        ], tokens)

    def testEntity(self):
        # type: () -> None

        # from
        # /home/andy/src/Python-3.12.4/Lib/test/xmltestdata/c14n-20/inC14N5.xml
        h = '&ent1;, &ent2;!'

        tokens = Lex(h)

        self.assertEqual([
            (h8_id.CharEntity, 6),
            (h8_id.RawData, 8),
            (h8_id.CharEntity, 14),
            (h8_id.RawData, 15),
            (h8_id.EndOfStream, 15),
        ], tokens)

    def testStartTag(self):
        # type: () -> None

        h = '<a>hi</a>'
        tokens = Lex(h)

        self.assertEqual([
            (h8_id.StartTag, 3),
            (h8_id.RawData, 5),
            (h8_id.EndTag, 9),
            (h8_id.EndOfStream, 9),
        ], tokens)

        # Make sure we don't consume too much
        h = '<a><source>1.7</source></a>'

        tokens = Lex(h)

        self.assertEqual([
            (h8_id.StartTag, 3),
            (h8_id.StartTag, 11),
            (h8_id.RawData, 14),
            (h8_id.EndTag, 23),
            (h8_id.EndTag, 27),
            (h8_id.EndOfStream, 27),
        ], tokens)

        return

        h = '''
        <configuration>
          <source>1.7</source>
        </configuration>'''

        tokens = Lex(h)

        self.assertEqual([
            (h8_id.RawData, 9),
            (h8_id.StartTag, 24),
            (h8_id.RawData, 9),
            (h8_id.EndOfStream, 9),
        ], tokens)

    def testBad(self):
        # type: () -> None
        h = '&'
        tokens = Lex(h)

        self.assertEqual([
            (h8_id.BadAmpersand, 1),
            (h8_id.EndOfStream, 1),
        ], tokens)

        h = '>'
        tokens = Lex(h)

        self.assertEqual([
            (h8_id.BadGreaterThan, 1),
            (h8_id.EndOfStream, 1),
        ], tokens)

    def testEndOfStream(self):
        # type: () -> None

        # NUL is end
        h = 'a\0b'
        tokens = Lex(h)

        self.assertEqual([
            (h8_id.RawData, 1),
            (h8_id.EndOfStream, 2),
        ], tokens)


if __name__ == '__main__':
    unittest.main()
