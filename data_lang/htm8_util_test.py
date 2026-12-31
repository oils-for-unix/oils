#!/usr/bin/env python2
from __future__ import print_function

import unittest

from data_lang import htm8
from data_lang import htm8_util
#from doctools.util import log


class LexerTest(unittest.TestCase):

    def testInvalid(self):
        # type: () -> None
        from data_lang.htm8_test import ValidTokenList
        for s in INVALID_LEX:
            try:
                tokens = ValidTokenList(s)
            except htm8.LexError as e:
                print(e)
            else:
                self.fail('Expected LexError %r' % s)

    def testValid(self):
        # type: () -> None

        from data_lang.htm8_test import Lex

        for s in VALID_LEX:
            tokens = Lex(s)
            print()


INVALID_LEX = [
    '< >',
    '<a><',
    '&amp<',
    '&<',
    # Hm > is allowed?
    #'a > b',
    'a < b',
    '<!-- unfinished comment',
    '<? unfinished processing',

    # HTM8 isn't XML
    '<?xml version="1.0"?>',
    '<![CDATA[ x ]]>',
    '<!ELEMENT br EMPTY>',
    '</div bad=attr> <a> <b>',

    # not allowed, but 3 > 4 is allowed
    '<a> 3 < 4 </a>',
    # Not a CDATA tag
    '<STYLEz><</STYLEz>',
]

VALID_LEX = [
    '<foo></foo>',
    '<foo x=y></foo>',
    #'<foo x="&"></foo>',
    '<foo x="&"></foo>',

    # Allowed with BadAmpersand
    '<p> x & y </p>',

    # No ambiguity
    '<img src=/ >',
    '<img src="/">',
    '<img src=foo/ >',
]

INVALID_PARSE = [
    '<a></b>',
    '<a>',  # missing closing tag
    '<meta></meta>',  # this is a self-closing tag
]

INVALID_ATTR_LEX = [
    # Ambiguous, should be ""
    '<img src=/>',
    '<img src= />',
    '<img src=foo/>',
    '<img src= foo/>',

    # Quoting
    '<img src=x"y">',
    "<img src=j''>",
]

VALID_PARSE = [
    '<!DOCTYPE html>\n',
    '<!DOCTYPE>',

    # empty strings
    '<p x=""></p>',
    "<p x=''></p>",
    '<self-closing a="b" />',

    # Inside <script>, <![CDATA[ is just text
    '<script><![CDATA[ <wtf> >< ]]></script>',

    # allowed, but 3 < 4 is not allowed
    '<a> 3 > 4 </a>',
    # allowed, like HTML5
    '<p x="3 < 4"></p>',
    '<p x="3 > 4"></p>',
    "<p x='3 > 4'></p>",
    '<a href=">"></a>',
    '<b><a href="foo">link</a></b>',

    # TODO: should be self-closing
    #'<meta><a></a>',
    '<meta><a></a>',

    # no attribute
    '<button disabled></button>',
    '<button disabled=></button>',
    '<button disabled= ></button>',

    # single quoted is pretty common
    "<a href='single'></a>",

    # Conceding to reality - I used these myself
    '<a href=ble.sh></a>',
    '<a href=foo.html></a>',
    '<foo x="&"></foo>',

    # caps
    '<foo></FOO>',
    '<Foo></fOO>',

    # capital VOID tag
    '<META><a></a>',
    '<script><</script>',
    # matching
    '<SCRipt><</SCRipt>',
    '<SCRIPT><</SCRIPT>',
    '<STYLE><</STYLE>',
    #'<SCRipt><</script>',

    # Regression test from blog
    '<script async src="https://platform.twitter.com/widgets.js" charset="utf-8"></script>'

    # Note: Python HTMLParser.py does DYNAMIC compilation of regex with re.I
    # flag to handle this!  Gah I want something faster.
    #'<script><</SCRIPT>',

    # TODO: Test <svg> and <math> ?
]

INVALID_TAG_LEX = [
    # bad attr
    '<a foo=bar !></a>',

    # missing quote
    '<a href="foo></a>',
]


class ValidateTest(unittest.TestCase):

    def testInvalid(self):
        # type: () -> None
        counters = htm8_util.Counters()
        for s in INVALID_LEX + INVALID_TAG_LEX + INVALID_ATTR_LEX:
            try:
                htm8_util.Validate(s, htm8_util.BALANCED_TAGS, counters)
            except htm8.LexError as e:
                print(e)
            else:
                self.fail('Expected LexError %r' % s)

        for s in INVALID_PARSE:
            try:
                htm8_util.Validate(s, htm8_util.BALANCED_TAGS, counters)
            except htm8.ParseError as e:
                print(e)
            else:
                self.fail('Expected ParseError')

    def testValid(self):
        # type: () -> None
        counters = htm8_util.Counters()
        for s in VALID_PARSE:
            print('HTML5 %r' % s)
            htm8_util.Validate(s, htm8_util.BALANCED_TAGS, counters)
            #print('HTML5 attrs %r' % counters.debug_attrs)


if __name__ == '__main__':
    unittest.main()
