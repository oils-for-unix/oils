#!/usr/bin/env python2
from __future__ import print_function
"""fmt_check.py

Check that the output HTML obeys the following rules:

 - No orphaned backticks '`' should be part of a `inline code block`
   (ie. any backticks not in a <code> block is treated as an error)
"""

import sys

from typing import List

from _devbuild.gen.htm8_asdl import h8_id
from data_lang import htm8
from data_lang import htm8_util
from doctools.util import log

# Backticks in text directly inside these tags are errors.  Text in other tags
# like <code> and <pre> is OK.
TEXT_TAGS = ['p', 'h1', 'h2', 'h3', 'a']


def _Location(filename, s, pos):
    # type: (str, str, int) -> str
    line_num = s.count('\n', 0, pos) + 1
    col = pos - (s.rfind('\n', 0, pos) + 1)
    return '%s:%d:%d' % (filename, line_num, col)


def CheckBackticks(filename, s):
    # type: (str, str) -> bool
    """Print errors, and return whether there were any."""
    has_error = False
    tag_stack = []  # type: List[str]

    lx = htm8.Lexer(s)
    pos = 0
    while True:
        tok_id, end_pos = lx.Read()
        if tok_id == h8_id.EndOfStream:
            break
        if tok_id == h8_id.Invalid:
            raise htm8.LexError('fmt_check got invalid token', s, pos)

        if tok_id == h8_id.StartTag:
            tag = lx.CanonicalTagName()
            if tag not in htm8_util.VOID_ELEMENTS:  # e.g. <meta>
                tag_stack.append(tag)

        elif tok_id == h8_id.EndTag:
            tag = lx.CanonicalTagName()
            popped = tag_stack.pop()
            if tag != popped:
                print(
                    '%s [WARN] Mismatched tag!' % _Location(filename, s, pos),
                    'Expected </%s> but got </%s>' % (popped, tag))

        elif tok_id == h8_id.RawData:
            if len(tag_stack) == 0 or tag_stack[-1] in TEXT_TAGS:
                text = s[pos:end_pos]
                if '`' in text:
                    print('%s [ERROR] Found stray backtick %r' %
                          (_Location(filename, s, pos), text))
                    has_error = True

        pos = end_pos

    return has_error


def main(argv):
    # type: (List[str]) -> None
    any_error = False
    for path in argv[1:]:
        if not path.endswith('.html'):
            raise RuntimeError('Expected %r to be a .html file' % path)

        with open(path) as f:
            this_error = CheckBackticks(path, f.read())
        any_error = any_error or this_error
        log("%s %s" % ("ER" if this_error else "OK", path))

    if any_error:
        raise RuntimeError("Formatting errors found")


if __name__ == '__main__':
    try:
        main(sys.argv)
    except RuntimeError as e:
        print('FATAL: %s' % e, file=sys.stderr)
        sys.exit(1)
