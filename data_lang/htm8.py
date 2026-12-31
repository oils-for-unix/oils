"""data_lang/htm8.py

TODO

- would be nice: migrate everything off of TagLexer() 
  - oils_doc.py and help_gen.py 
  - this old API is stateful and uses Python iterators, which is problematic
  - maybe we can use a better CSS selector abstraction

API:
- Get rid of Reset()?

Features:

- work on ToXml() test cases?  This is another text of AttrLexer

Docs:

- Copy all errors into doc/ref/chap-errors.md
  - This helps understand the language

C++:
- UTF-8 check, like JSON8
- re2c
  - port lexer, which will fix static typing issues
  - the abstraction needs to support submatch?
    - for finding the end of a tag, etc.?
  - and what about no match?

- harmonize LexError and ParseError with data_lang/j8.py, which uses
  error.Decode(msg, ..., cur_line_num)
"""

import re

from typing import Dict, List, Tuple, Optional, IO, Any

from _devbuild.gen.htm8_asdl import (h8_id, h8_id_t, attr_name, attr_name_t,
                                     attr_name_str, attr_value_e, attr_value_t,
                                     h8_val_id)
from doctools.util import log


class LexError(Exception):
    """
    Examples of lex errors:

    - h8_id.Invalid, like <> or &&
    - Unclosed <!--  <?  <![CDATA[  <script>  <style>
    """

    def __init__(self, msg, code_str, start_pos):
        # type: (str, str, int) -> None
        self.msg = msg
        self.code_str = code_str
        self.start_pos = start_pos

    def __str__(self):
        # type: () -> str
        return '(LexError %r %r)' % (
            self.msg, self.code_str[self.start_pos:self.start_pos + 20])


def _FindLineNum(s, error_pos):
    # type: (str, int) -> int
    current_pos = 0
    line_num = 1
    while True:
        newline_pos = s.find('\n', current_pos)
        #log('current = %d, N %d, line %d', current_pos, newline_pos, line_num)

        if newline_pos == -1:  # this is the last line
            return line_num
        if newline_pos >= error_pos:
            return line_num
        line_num += 1
        current_pos = newline_pos + 1


class ParseError(Exception):
    """
    Examples of parse errors

    - unbalanced tag structure
    - ul_table.py errors
    """

    def __init__(self, msg, s=None, start_pos=-1):
        # type: (str, Optional[str], int) -> None
        self.msg = msg
        self.s = s
        self.start_pos = start_pos

    def __str__(self):
        # type: () -> str
        if self.s is not None:
            assert self.start_pos != -1, self.start_pos
            snippet = (self.s[self.start_pos:self.start_pos + 20])

            line_num = _FindLineNum(self.s, self.start_pos)
        else:
            snippet = ''
            line_num = -1
        msg = 'line %d: %r %r' % (line_num, self.msg, snippet)
        return msg


class Output(object):
    """Output for sed-like "replacement" model.

    Takes an underlying input buffer and an output file.  Maintains a position
    in the input buffer.

    Print FROM the input or print new text to the output.
    """

    def __init__(self, s, f, left_pos=0, right_pos=-1):
        # type: (str, IO[str], int, int) -> None
        self.s = s
        self.f = f
        self.pos = left_pos
        self.right_pos = len(s) if right_pos == -1 else right_pos

    def SkipTo(self, pos):
        # type: (int) -> None
        """Skip to a position."""
        self.pos = pos

    def PrintUntil(self, pos):
        # type: (int) -> None
        """Print until a position."""
        piece = self.s[self.pos:pos]
        self.f.write(piece)
        self.pos = pos

    def PrintTheRest(self):
        # type: () -> None
        """Print until the end of the string."""
        self.PrintUntil(self.right_pos)

    def Print(self, s):
        # type: (str) -> None
        """Print text to the underlying buffer."""
        self.f.write(s)


def MakeLexer(rules):
    return [(re.compile(pat, re.VERBOSE), i) for (pat, i) in rules]


#
# Lexers
#

_NAME_RE = r'[a-zA-Z][a-zA-Z0-9:_\-]*'  # must start with letter

CHAR_LEX = [
    # Characters
    # https://www.w3.org/TR/xml/#sec-references
    (r'&\# [0-9]+ ;', h8_id.DecChar),
    (r'&\# x[0-9a-fA-F]+ ;', h8_id.HexChar),
    # TODO: shouldn't use _NAME_RE?  Just letters
    (r'& %s ;' % _NAME_RE, h8_id.CharEntity),
    # Allow unquoted, and quoted
    (r'&', h8_id.BadAmpersand),
]

HTM8_LEX = CHAR_LEX + [
    # TODO: CommentBegin, ProcessingBegin, CDataBegin could have an additional
    # action associated with them?  The ending substring
    (r'<!--', h8_id.CommentBegin),

    # Processing instruction are used for the XML header:
    # <?xml version="1.0" encoding="UTF-8"?>
    # They are technically XML-only, but in HTML5, they are another kind of
    # comment:
    #
    #   https://developer.mozilla.org/en-US/docs/Web/API/ProcessingInstruction
    #
    (r'<\?', h8_id.ProcessingBegin),
    # Not necessary in HTML5, but occurs in XML
    (r'<!\[CDATA\[', h8_id.CDataBegin),  # <![CDATA[

    # Markup declarations
    # - In HTML5, there is only <!DOCTYPE html>
    # - XML has 4 more declarations: <!ELEMENT ...> ATTLIST ENTITY NOTATION
    #   - these seem to be part of DTD
    #   - it's useful to skip these, and be able to parse the rest of the document
    # - Note: < is allowed?
    (r'<! [^>\x00]+ >', h8_id.Decl),

    # Tags
    # Notes:
    # - Lexer._ReadAttrs() lexes the attributes after <a, and decides if it's
    #   a StartTag <a> or a StartEndTag <br/>
    # - We don't allow leading whitespace
    (r'</ (%s) >' % _NAME_RE, h8_id.EndTag),
    (r'< (%s)' % _NAME_RE, h8_id.TagBegin),

    # HTML5 allows unescaped > in raw data, but < is not allowed.
    # https://stackoverflow.com/questions/10462348/right-angle-bracket-in-html
    #
    # - My early blog has THREE errors when disallowing >
    # - So do some .wwz files
    (r'[^&<>\x00]+', h8_id.RawData),
    (r'>', h8_id.BadGreaterThan),
    # NUL is the end, an accomodation for re2c.  Like we do in frontend/match.
    (r'\x00', h8_id.EndOfStream),
    # This includes < - it is not BadLessThan because it's NOT recoverable
    (r'[^\x00]', h8_id.Invalid),
]

# Old notes:
#
# Non-greedy matches are regular and can be matched in linear time
# with RE2.
#
# https://news.ycombinator.com/item?id=27099798
#

# This person tried to do it with a regex:
#
# https://skeptric.com/html-comment-regexp/index.html

# . is any char except newline
# https://re2c.org/manual/manual_c.html

# Discarded options
#(r'<!-- .*? -->', h8_id.Comment),

# Hack from Claude: \s\S instead of re.DOTALL.  I don't like this
#(r'<!-- [\s\S]*? -->', h8_id.Comment),
#(r'<!-- (?:.|[\n])*? -->', h8_id.Comment),

HTM8_LEX_COMPILED = MakeLexer(HTM8_LEX)


def _MatchFirst(rules, s, pos):
    # type: (List[Tuple[Any, int]], str, int) -> Tuple[int, Any]
    """The ID and match object of the first rule that matches.

    Like _LongestMatch() in frontend/match.py, the end of s acts like the NUL
    terminator that C++ strings have, so the \x00 rules match there.
    """
    if pos >= len(s):
        s = '\0'
        pos = 0
    for pat, tok_id in rules:
        m = pat.match(s, pos)
        if m:
            return tok_id, m
    raise AssertionError('No rule matched at %d' % pos)


def _Canonical(name):
    # type: (str) -> str
    """Tag and attribute names are case-insensitive."""
    # Most names are already lower case, so avoid allocation with this
    # conditional
    if name.islower():
        return name
    else:
        return name.lower()


# Each attribute of a tag takes this many ints in Lexer.attr_spans:
#
#   name_start, name_end, equal_end, val_start, val_end
#
# val_start and val_end are -1 for <a missing> and <a empty=>
_ATTR_SIZE = 5


class Lexer(object):

    def __init__(self,
                 s,
                 left_pos=0,
                 right_pos=-1,
                 no_special_tags=False,
                 no_ambiguous_slash=False):
        # type: (str, int, int, bool, bool) -> None
        """
        Args:
          no_special_tags: for XML, <script> and <style> aren't special
          no_ambiguous_slash: <img src=/> is an error, rather than
            src="/", as in HTML5
        """
        self.s = s
        self.pos = left_pos
        self.right_pos = len(s) if right_pos == -1 else right_pos
        self.no_special_tags = no_special_tags
        self.no_ambiguous_slash = no_ambiguous_slash

        # string -> compiled regex pattern object
        self.cache = {}  # type: Dict[str, Any]

        # either </script> or </style> - we search until we see that
        self.search_state = None  # type: Optional[str]

        # Position of tag name, if applicable
        # - Set after you get a StartTag, EndTag, or StartEndTag
        # - Unset on other tags
        self.tag_pos_left = -1
        self.tag_pos_right = -1

        # Attributes of the current StartTag or StartEndTag, lexed eagerly.
        # The list is reused, so it only allocates when it grows.  See
        # _ATTR_SIZE.
        self.attr_spans = []  # type: List[int]
        self.attr_kinds = []  # type: List[attr_value_t]
        self.num_attrs = 0

    def _Read(self):
        # type: () -> Tuple[h8_id_t, int]
        if self.pos == self.right_pos:
            return h8_id.EndOfStream, self.pos

        assert self.pos < self.right_pos, self.pos

        if self.search_state is not None and not self.no_special_tags:
            # TODO: case-insensitive search for </SCRIPT> <SCRipt> ?
            #
            # Another strategy: enter a mode where we find ONLY the end tag
            # regex, and any data that's not <, and then check the canonical
            # tag name for 'script' or 'style'.
            pos = self.s.find(self.search_state, self.pos)
            if pos == -1:
                raise LexError('Unterminated <script> or <style>', self.s,
                               self.pos)
            self.search_state = None
            # beginning
            return h8_id.HtmlCData, pos

        # Find the first match.
        # Note: frontend/match.py uses _LongestMatch(), which is different!
        # TODO: reconcile them.  This lexer should be expressible in re2c.

        for pat, tok_id in HTM8_LEX_COMPILED:
            m = pat.match(self.s, self.pos)
            if m:
                self.num_attrs = 0
                if tok_id in (h8_id.TagBegin, h8_id.EndTag):
                    self.tag_pos_left = m.start(1)
                    self.tag_pos_right = m.end(1)
                else:
                    # Reset state
                    self.tag_pos_left = -1
                    self.tag_pos_right = -1

                if tok_id == h8_id.CommentBegin:
                    pos = self.s.find('-->', self.pos)
                    if pos == -1:
                        raise LexError('Unterminated <!--', self.s, self.pos)
                    return h8_id.Comment, pos + 3  # -->

                if tok_id == h8_id.ProcessingBegin:
                    pos = self.s.find('?>', self.pos)
                    if pos == -1:
                        raise LexError('Unterminated <?', self.s, self.pos)
                    return h8_id.Processing, pos + 2  # ?>

                if tok_id == h8_id.CDataBegin:
                    pos = self.s.find(']]>', self.pos)
                    if pos == -1:
                        # unterminated <![CDATA[
                        raise LexError('Unterminated <![CDATA[', self.s,
                                       self.pos)
                    return h8_id.CData, pos + 3  # ]]>

                if tok_id == h8_id.TagBegin:
                    tok_id, end_pos = self._ReadAttrs(m.end())
                    if tok_id == h8_id.StartTag:
                        # TODO: reduce allocations
                        if (self.TagNameEquals('script') or
                                self.TagNameEquals('style')):
                            # <SCRipt a=b>  -> </SCRipt>
                            self.search_state = ('</' +
                                                 self._LiteralTagName() + '>')
                    return tok_id, end_pos

                return tok_id, m.end()
        else:
            raise AssertionError('h8_id.Invalid rule should have matched')

    def _AppendAttr(self, name_start, name_end, equal_end, val_kind, val_start,
                    val_end):
        # type: (int, int, int, attr_value_t, int, int) -> None
        n = self.num_attrs
        if n == len(self.attr_kinds):
            self.attr_spans.extend([0] * _ATTR_SIZE)
            self.attr_kinds.append(val_kind)
        else:
            self.attr_kinds[n] = val_kind

        a = self.attr_spans
        i = n * _ATTR_SIZE
        a[i] = name_start
        a[i + 1] = name_end
        a[i + 2] = equal_end
        a[i + 3] = val_start
        a[i + 4] = val_end
        self.num_attrs += 1

    def _ReadQuoted(self, pos, quote_id):
        # type: (int, h8_id_t) -> int
        """Read the inside of "" or '', starting after the opening quote.

        Returns the position of the closing quote, or -1.
        """
        while True:
            tok_id, m = _MatchFirst(QUOTED_VALUE_LEX_COMPILED, self.s, pos)
            if tok_id == h8_id.Invalid:  # e.g. a missing quote
                return -1
            if tok_id == quote_id:
                return pos
            pos = m.end(0)

    def _ReadAttrs(self, pos):
        # type: (int) -> Tuple[h8_id_t, int]
        """Read the attributes after <a, up to > or />.

        Returns StartTag, StartEndTag, or Invalid, and the end position.
        """
        s = self.s
        while True:
            a, m = _MatchFirst(A_NAME_LEX_COMPILED, s, pos)
            if a == attr_name.Invalid:  # e.g. <a !>
                return h8_id.Invalid, pos

            if a == attr_name.Done:
                if m.group(1) is None:
                    return h8_id.StartTag, m.end(0)
                else:
                    return h8_id.StartEndTag, m.end(0)

            # attr_name.Ok
            name_start = m.start(1)
            name_end = m.end(1)
            equal_end = m.end(0)  # XML conversion needs this

            if m.group(2) is None:  # <a missing>
                self._AppendAttr(name_start, name_end, equal_end,
                                 attr_value_e.Missing, -1, -1)
                # Don't consume the space after the name, which separates it
                # from the next one
                pos = name_end
                continue

            pos = equal_end
            v, m = _MatchFirst(A_VALUE_LEX_COMPILED, s, pos)

            if v == h8_val_id.UnquotedVal:  # <a href=foo>
                val_end = m.end(0)
                if (self.no_ambiguous_slash and s[val_end - 1] == '/' and
                        val_end < len(s) and s[val_end] == '>'):
                    return h8_id.Invalid, val_end - 1
                self._AppendAttr(name_start, name_end, equal_end,
                                 attr_value_e.Unquoted, pos, val_end)
                pos = val_end

            elif v in (h8_val_id.DoubleQuote, h8_val_id.SingleQuote):
                if v == h8_val_id.DoubleQuote:
                    quote_id = h8_id.DoubleQuote
                    val_kind = attr_value_e.DoubleQuoted
                else:
                    quote_id = h8_id.SingleQuote
                    val_kind = attr_value_e.SingleQuoted

                val_start = m.end(0)
                val_end = self._ReadQuoted(val_start, quote_id)
                if val_end == -1:
                    return h8_id.Invalid, val_start
                self._AppendAttr(name_start, name_end, equal_end, val_kind,
                                 val_start, val_end)
                pos = val_end + 1  # past the closing quote

            else:  # h8_val_id.NoMatch, e.g. <a empty=>
                self._AppendAttr(name_start, name_end, equal_end,
                                 attr_value_e.Empty, -1, -1)

    def NumAttrs(self):
        # type: () -> int
        """The number of attributes of the current StartTag or StartEndTag."""
        return self.num_attrs

    def _AttrIndex(self, name):
        # type: (str) -> int
        """The index of the first attribute with this lower case name, or -1."""
        a = self.attr_spans
        for i in xrange(self.num_attrs):
            j = i * _ATTR_SIZE
            # TODO: compare in place, without allocating
            if _Canonical(self.s[a[j]:a[j + 1]]) == name:
                return i
        return -1

    def AttrValueSpan(self, name):
        # type: (str) -> Tuple[int, int]
        """The (start, end) of an attribute's value, as written.

        Returns (-1, -1) if the attribute isn't there, or has no value, like
        <a missing> or <a empty=>.
        """
        i = self._AttrIndex(name)
        if i == -1:
            return -1, -1
        j = i * _ATTR_SIZE
        return self.attr_spans[j + 3], self.attr_spans[j + 4]

    def GetAttrRaw(self, name):
        # type: (str) -> Optional[str]
        """The value of an attribute as written, or None if it isn't there.

        Entities like &amp; aren't decoded.  <a missing> and <a empty=> give ''.
        """
        i = self._AttrIndex(name)
        if i == -1:
            return None
        j = i * _ATTR_SIZE
        start = self.attr_spans[j + 3]
        if start == -1:
            return ''
        return self.s[start:self.attr_spans[j + 4]]

    def AllAttrsRawSlice(self):
        # type: () -> List[Tuple[int, int, int, attr_value_t, int, int]]
        """All attributes, as tuples of positions, and the kind of value:

          (name_start, name_end, equal_end, attr_value_t, val_start, val_end)
        """
        a = self.attr_spans
        result = []  # type: List[Tuple[int, int, int, attr_value_t, int, int]]
        for i in xrange(self.num_attrs):
            j = i * _ATTR_SIZE
            result.append((a[j], a[j + 1], a[j + 2], self.attr_kinds[i],
                           a[j + 3], a[j + 4]))
        return result

    def AllAttrsRaw(self):
        # type: () -> List[Tuple[str, str]]
        """All attributes, like [('class', 'foo'), ('href', '?a=1&amp;b=2')]

        The values are as written, so entities aren't decoded.
        """
        a = self.attr_spans
        s = self.s
        pairs = []  # type: List[Tuple[str, str]]
        for i in xrange(self.num_attrs):
            j = i * _ATTR_SIZE
            name = s[a[j]:a[j + 1]]
            val_start = a[j + 3]
            val = '' if val_start == -1 else s[val_start:a[j + 4]]
            pairs.append((name, val))
        return pairs

    def TagNamePos(self):
        # type: () -> int
        """The right position of the tag pos"""
        assert self.tag_pos_right != -1, self.tag_pos_right
        return self.tag_pos_right

    def TagNameEquals(self, expected):
        # type: (str) -> bool
        assert self.tag_pos_left != -1, self.tag_pos_left
        assert self.tag_pos_right != -1, self.tag_pos_right

        # TODO: In C++, this does not need an allocation.  Can we test
        # directly?
        return expected == self.CanonicalTagName()

    def _LiteralTagName(self):
        # type: () -> str
        assert self.tag_pos_left != -1, self.tag_pos_left
        assert self.tag_pos_right != -1, self.tag_pos_right

        return self.s[self.tag_pos_left:self.tag_pos_right]

    def CanonicalTagName(self):
        # type: () -> str
        # TODO: _Canonical() could go in the mycpp runtime?
        return _Canonical(self._LiteralTagName())

    def Read(self):
        # type: () -> Tuple[h8_id_t, int]
        tok_id, end_pos = self._Read()
        self.pos = end_pos  # advance
        return tok_id, end_pos

    def LookAhead(self, regex):
        # type: (str) -> bool
        """
        Currently used for ul_table.py.  But taking a dynamic regex string is
        not the right interface.
        """
        # Cache the regex compilation.  This could also be LookAheadFor(THEAD)
        # or something.
        pat = self.cache.get(regex)
        if pat is None:
            pat = re.compile(regex)
            self.cache[regex] = pat

        m = pat.match(self.s, self.pos)
        return m is not None


A_NAME_LEX = [
    # Leading whitespace is required, to separate attributes.
    #
    # If the = is not present, then we set the lexer in a state for
    # attr_value_e.Missing.
    (r'\s+ (%s) \s* (=)? \s*' % _NAME_RE, attr_name.Ok),
    # unexpected EOF

    # The closing > or /> is treated as end of stream, and it's not an error.
    (r'\s* (/)? >', attr_name.Done),

    # This includes < - it is not BadLessThan because it's NOT recoverable
    (r'[^\x00]', attr_name.Invalid),
    # NUL is the end, like frontend/match.  It's an error inside a tag.
    (r'\x00', attr_name.Invalid),
]

A_NAME_LEX_COMPILED = MakeLexer(A_NAME_LEX)

# Here we just loop on regular tokens
#
# Examples:
# <a href = unquoted&amp;foo >
# <a href = unquoted&foo >     # BadAmpersand is allowed I guess
# <a href ="unquoted&foo" >    # double quoted
# <a href ='unquoted&foo' >    # single quoted
# <a href = what"foo" >        # HTML5 allows this, but we could disallow it if
# it's not common.  It opens up the j"" and $"" extensions
# <a href = what'foo' >        # ditto

_UNQUOTED_VALUE = r'''[^ \t\r\n<>&"'\x00]+'''

# What comes after = ?
A_VALUE_LEX = [
    (r'"', h8_val_id.DoubleQuote),
    (r"'", h8_val_id.SingleQuote),
    (_UNQUOTED_VALUE, h8_val_id.UnquotedVal),
    (r'[^\x00]', h8_val_id.NoMatch),
    (r'\x00', h8_val_id.NoMatch),
]

A_VALUE_LEX_COMPILED = MakeLexer(A_VALUE_LEX)

# What's inside "" or '' ?
QUOTED_VALUE_LEX = CHAR_LEX + [
    (r'"', h8_id.DoubleQuote),
    (r"'", h8_id.SingleQuote),
    (r'<', h8_id.BadLessThan),  # BadAmpersand is in CharLex

    # TODO: think about whitespace for efficient class= queries?
    #(r'[ \r\n\t]', h8_id.Whitespace),  # terminates unquoted values
    # > is allowed, like HTML5: <a title="x > y">
    (r'''[^"'<&\x00]+''', h8_id.RawData),
    # NUL is the end, like frontend/match.  It means a missing quote.
    (r'\x00', h8_id.Invalid),
]

QUOTED_VALUE_LEX_COMPILED = MakeLexer(QUOTED_VALUE_LEX)


class AttrLexer(object):
    """
    Typical usage:

    while True:
        n, start_pos, end_pos = attr_lx.ReadName()
        if n == attr_name.Ok:
            if attr_lx.AttrNameEquals('div'):
              print('div')

            # TODO: also pass Optional[List[]] out_tokens?
            v, start_pos, end_pos = attr_lx.ReadValue()
    """

    def __init__(self, s):
        # type: (str) -> None
        self.s = s

        self.tok_id = h8_id.Invalid  # Uninitialized
        self.tag_name_pos = -1  # Invalid
        self.tag_end_pos = -1
        self.must_not_exceed_pos = -1

        self.pos = -1

        self.name_start = -1
        self.name_end = -1
        self.equal_end = -1
        self.next_value_is_missing = False

        self.init_t = -1
        self.init_e = -1

    def Init(self, tok_id, tag_name_pos, end_pos):
        # type: (h8_id_t, int, int) -> None
        """Initialize so we can read names and values.

        Example:
          'x <a y>'  # tag_name_pos=4, end_pos=6
          'x <a>'    # tag_name_pos=4, end_pos=4

        The Init() method is used to reuse instances of the AttrLexer object.
        """
        assert tag_name_pos >= 0, tag_name_pos
        assert end_pos >= 0, end_pos

        #log('TAG NAME POS %d', tag_name_pos)

        self.tok_id = tok_id
        self.tag_name_pos = tag_name_pos
        self.end_pos = end_pos

        # Check for ambiguous <img src=/>
        if tok_id == h8_id.StartTag:
            self.must_not_exceed_pos = end_pos - 1  # account for >
        elif tok_id == h8_id.StartEndTag:
            self.must_not_exceed_pos = end_pos - 2  # account for />
        else:
            raise AssertionError(tok_id)

        self.pos = tag_name_pos

        # For Reset()
        self.init_t = tag_name_pos
        self.init_e = end_pos

    def Reset(self):
        # type: () -> None

        # TODO: maybe GetAttrRaw() should call this directly?  But not any of
        # the AllAttrs() methods?
        self.tag_name_pos = self.init_t
        self.end_pos = self.init_e
        self.pos = self.init_t

    def ReadName(self):
        # type: () -> Tuple[attr_name_t, int, int, int]
        """Reads the attribute name

        EOF case: 
          <a>
          <a >

        Error case:
          <a !>
          <a foo=bar !>
        """
        for pat, a in A_NAME_LEX_COMPILED:
            m = pat.match(self.s, self.pos)
            #log('ReadName() matching %r at %d', self.s, self.pos)
            if m:
                #log('ReadName() tag_name_pos %d pos, %d %s', self.tag_name_pos, self.pos, m.groups())
                if a == attr_name.Invalid:
                    #log('m.groups %s', m.groups())
                    return attr_name.Invalid, -1, -1, -1

                self.pos = m.end(0)  # Advance if it's not invalid

                if a == attr_name.Ok:
                    #log('%r', m.groups())
                    self.name_start = m.start(1)
                    self.name_end = m.end(1)
                    self.equal_end = m.end(0)  # XML conversion needs this
                    # Is the equals sign missing?  Set state.
                    if m.group(2) is None:
                        self.next_value_is_missing = True
                        # HACK: REWIND, since we don't want to consume whitespace
                        self.pos = self.name_end
                    else:
                        self.next_value_is_missing = False
                    return attr_name.Ok, self.name_start, self.name_end, self.equal_end
                else:
                    # Reset state - e.g. you must call AttrNameEquals
                    self.name_start = -1
                    self.name_end = -1

                if a == attr_name.Done:
                    return attr_name.Done, -1, -1, -1
        else:
            context = self.s[self.pos:]
            #log('s %r %d', self.s, self.pos)
            raise AssertionError('h8_id.Invalid rule should have matched %r' %
                                 context)

    def _CanonicalAttrName(self):
        # type: () -> str
        """Return the lower case attribute name.

        Must call after ReadName()
        """
        assert self.name_start >= 0, self.name_start
        assert self.name_end >= 0, self.name_end

        attr_name = self.s[self.name_start:self.name_end]
        if attr_name.islower():
            return attr_name
        else:
            return attr_name.lower()

    def AttrNameEquals(self, expected):
        # type: (str) -> bool
        """
        Must call after ReadName()

        TODO: This can be optimized to be "in place", with zero allocs.
        """
        return expected == self._CanonicalAttrName()

    def _QuotedRead(self):
        # type: () -> Tuple[h8_id_t, int]

        for pat, tok_id in QUOTED_VALUE_LEX_COMPILED:
            # BUG: We can OVER-READ what the segement lexer gave us, e.g. with
            # <a href=">"> - the inside > ends it
            m = pat.match(self.s, self.pos)
            if m:
                end_pos = m.end(0)  # Advance
                #log('_QuotedRead %r', self.s[self.pos:end_pos])
                return tok_id, end_pos
        else:
            context = self.s[self.pos:self.pos + 10]
            raise AssertionError('h8_id.Invalid rule should have matched %r' %
                                 context)

    def ReadValue(self, tokens_out=None):
        # type: (Optional[List[Tuple[h8_id, int]]]) -> Tuple[attr_value_t, int, int]
        """Read the attribute value.

        In general, it is escaped or "raw"

        Can only be called after a SUCCESSFUL ReadName().
        Assuming ReadName() returned a value, this should NOT fail.
        """
        # ReadName() invariant
        assert self.name_start >= 0, self.name_start
        assert self.name_end >= 0, self.name_end

        self.name_start = -1
        self.name_end = -1

        if self.next_value_is_missing:
            # Do not advance self.pos
            #log('-> MISSING pos %d : %r', self.pos, self.s[self.pos:])
            return attr_value_e.Missing, -1, -1

        # Now read " ', unquoted or empty= is valid too.
        for pat, a in A_VALUE_LEX_COMPILED:
            m = pat.match(self.s, self.pos)
            if m:
                first_end_pos = m.end(0)
                # We shouldn't go past the end
                assert first_end_pos <= self.end_pos, \
                        'first_end_pos = %d should be less than self.end_pos = %d' % (first_end_pos, self.end_pos)
                #log('m %s', m.groups())

                # Note: Unquoted value can't contain &amp; etc. now, so there
                # is no unquoting, and no respecting tokens_raw.
                if a == h8_val_id.UnquotedVal:
                    if first_end_pos > self.must_not_exceed_pos:
                        #log('first_end_pos %d', first_end_pos)
                        #log('must_not_exceed_pos %d', self.must_not_exceed_pos)
                        raise LexError(
                            'Ambiguous slash: last attribute should be quoted',
                            self.s, first_end_pos)
                    self.pos = first_end_pos  # Advance
                    return attr_value_e.Unquoted, m.start(0), first_end_pos

                # TODO: respect tokens_out
                if a == h8_val_id.DoubleQuote:
                    self.pos = first_end_pos
                    while True:
                        tok_id, q_end_pos = self._QuotedRead()
                        #log('self.pos %d q_end_pos %d', self.pos, q_end_pos)
                        if tok_id == h8_id.Invalid:
                            raise LexError(
                                'ReadValue() got invalid token (DQ)', self.s,
                                self.pos)
                        if tok_id == h8_id.DoubleQuote:
                            right_pos = self.pos
                            self.pos = q_end_pos  # Advance past "
                            return attr_value_e.DoubleQuoted, first_end_pos, right_pos
                        self.pos = q_end_pos  # Advance _QuotedRead

                # TODO: respect tokens_out
                if a == h8_val_id.SingleQuote:
                    self.pos = first_end_pos
                    while True:
                        tok_id, q_end_pos = self._QuotedRead()
                        if tok_id == h8_id.Invalid:
                            raise LexError(
                                'ReadValue() got invalid token (SQ)', self.s,
                                self.pos)
                        if tok_id == h8_id.SingleQuote:
                            right_pos = self.pos
                            self.pos = q_end_pos  # Advance past "
                            return attr_value_e.SingleQuoted, first_end_pos, right_pos
                        self.pos = q_end_pos  # Advance _QuotedRead

                if a == h8_val_id.NoMatch:
                    # <a foo = >
                    return attr_value_e.Empty, -1, -1
        else:
            raise AssertionError('h8_val_id.NoMatch rule should have matched')


def GetAttrRaw(attr_lx, name):
    # type: (AttrLexer, str) -> Optional[str]
    while True:
        n, name_start, name_end, _ = attr_lx.ReadName()
        #log('==> ReadName %s %d %d', attr_name_str(n), name_start, name_end)
        if n == attr_name.Ok:
            if attr_lx.AttrNameEquals(name):
                v, val_start, val_end = attr_lx.ReadValue()
                return attr_lx.s[val_start:val_end]
            else:
                # Problem with stateful API: You are forced to either ReadValue()
                # or SkipVlaue()
                attr_lx.ReadValue()
        elif n == attr_name.Done:
            break
        elif n == attr_name.Invalid:
            raise LexError('GetAttrRaw() got invalid token', attr_lx.s,
                           attr_lx.pos)
        else:
            raise AssertionError()

    return None


def AllAttrsRawSlice(attr_lx):
    # type: (AttrLexer) -> List[Tuple[int, int, int, attr_value_t, int, int]]
    result = []
    while True:
        n, name_start, name_end, equal_end = attr_lx.ReadName()
        if 0:
            log('  AllAttrsRaw ==> ReadName %s %d %d %r', attr_name_str(n),
                name_start, name_end, attr_lx.s[attr_lx.pos:attr_lx.pos + 10])
        if n == attr_name.Ok:
            #name = attr_lx.s[name_start:name_end]
            #log('  Name %r', name)

            v, val_start, val_end = attr_lx.ReadValue()
            #val = attr_lx.s[val_start:val_end]
            #log('  ReadValue %r', val)
            result.append(
                (name_start, name_end, equal_end, v, val_start, val_end))
        elif n == attr_name.Done:
            break
        elif n == attr_name.Invalid:
            raise LexError('AllAttrsRaw() got invalid token', attr_lx.s,
                           attr_lx.pos)
        else:
            raise AssertionError()

    return result


def AllAttrsRaw(attr_lx):
    # type: (AttrLexer) -> List[Tuple[str, str]]
    """
    Get a list of pairs [('class', 'foo'), ('href', '?foo=1&amp;bar=2')]

    The quoted values may be escaped.  We would need another lexer to
    unescape them.
    """
    slices = AllAttrsRawSlice(attr_lx)
    pairs = []
    s = attr_lx.s
    for name_start, name_end, equal_end, val_id, val_start, val_end in slices:
        n = s[name_start:name_end]
        v = s[val_start:val_end]
        pairs.append((n, v))
    return pairs
