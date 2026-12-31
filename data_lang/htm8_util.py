#!/usr/bin/env python2

import sys

from typing import List, Tuple

from _devbuild.gen.htm8_asdl import h8_id, h8_id_str
from data_lang import htm8
from data_lang.htm8 import Lexer, LexError, ParseError
from doctools.util import log

# https://developer.mozilla.org/en-US/docs/Glossary/Void_element
VOID_ELEMENTS = [
    'area',
    'base',
    'br',
    'col',
    'embed',
    'hr',
    'img',
    'input',
    'link',
    'meta',
    'param',
    'source',
    'track',
    'wbr',
]

BALANCED_TAGS = 1 << 3  # are tags balanced?


def Validate(contents, flags, counters):
    # type: (str, int, Counters) -> None

    lx = htm8.Lexer(contents, no_ambiguous_slash=True)
    tokens = []
    start_pos = 0
    tag_stack = []
    while True:
        tok_id, end_pos = lx.Read()
        #log('TOP %s %r', h8_id_str(tok_id), contents[start_pos:end_pos])

        if tok_id == h8_id.Invalid:
            raise LexError('Validate() got invalid token', contents, start_pos)
        if tok_id == h8_id.EndOfStream:
            break

        tokens.append((tok_id, end_pos))

        if tok_id == h8_id.StartEndTag:
            counters.num_start_end_tags += 1
            counters.num_attrs += lx.NumAttrs()

        elif tok_id == h8_id.StartTag:
            counters.num_start_tags += 1
            counters.num_attrs += lx.NumAttrs()

            #counters.debug_attrs.extend(all_attrs)

            if flags & BALANCED_TAGS:
                tag_name = lx.CanonicalTagName()
                # e.g. <meta> is considered self-closing, like <meta/>
                if tag_name not in VOID_ELEMENTS:
                    tag_stack.append(tag_name)

            counters.max_tag_stack = max(counters.max_tag_stack,
                                         len(tag_stack))
        elif tok_id == h8_id.EndTag:
            if flags & BALANCED_TAGS:
                try:
                    expected = tag_stack.pop()
                except IndexError:
                    raise ParseError('Tag stack empty',
                                     s=contents,
                                     start_pos=start_pos)

                actual = lx.CanonicalTagName()
                if expected != actual:
                    raise ParseError(
                        'Got unexpected closing tag %r; opening tag was %r' %
                        (contents[start_pos:end_pos], expected),
                        s=contents,
                        start_pos=start_pos)

        start_pos = end_pos

    if len(tag_stack) != 0:
        raise ParseError('Missing closing tags at end of doc: %s' %
                         ' '.join(tag_stack),
                         s=contents,
                         start_pos=start_pos)

    counters.num_tokens += len(tokens)


class Counters(object):

    def __init__(self):
        # type: () -> None
        self.num_tokens = 0
        self.num_start_tags = 0
        self.num_start_end_tags = 0
        self.num_attrs = 0
        self.max_tag_stack = 0
        self.num_val_tokens = 0

        #self.debug_attrs = []


def main(argv):
    # type: (List[str]) -> int
    action = argv[1]

    if action == 'tokens':
        contents = sys.stdin.read()

        lx = Lexer(contents)
        start_pos = 0
        while True:
            tok_id, end_pos = lx.Read()
            if tok_id == h8_id.Invalid:
                raise LexError('Invalid token', contents, start_pos)
            if tok_id == h8_id.EndOfStream:
                break

            frag = contents[start_pos:end_pos]
            log('%d %s %r', end_pos, h8_id_str(tok_id), frag)
            start_pos = end_pos

        return 0

    elif action in ('lex-htm8', 'parse-htm8'):

        errors = []  # type: List[Tuple[str, Exception]]
        counters = Counters()

        flags = 0
        if action.startswith('parse-'):
            flags |= BALANCED_TAGS

        i = 0
        for line in sys.stdin:
            filename = line.strip()
            with open(filename) as f:
                contents = f.read()

            try:
                Validate(contents, flags, counters)
            except LexError as e:
                log('Lex error in %r: %s', filename, e)
                errors.append((filename, e))
            except ParseError as e:
                log('Parse error in %r: %s', filename, e)
                errors.append((filename, e))
            i += 1

        log('')
        log('%10d tokens', counters.num_tokens)
        log('%10d start/end tags', counters.num_start_end_tags)
        log('%10d start tags', counters.num_start_tags)
        log('%10d attrs', counters.num_attrs)
        log('%10d max tag stack depth', counters.max_tag_stack)
        log('%10d attr val tokens', counters.num_val_tokens)
        log('%10d errors', len(errors))
        if len(errors):
            return 1
        return 0

    elif action == 'todo':
        # Other algorithms:
        #
        # - select first subtree with given ID
        #   - this requires understanding the void tags I suppose
        # - select all subtrees that have a class
        # - materialize DOM

        # Safe-HTM8?  This is a filter
        return 0

    else:
        raise RuntimeError('Invalid action %r' % action)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
