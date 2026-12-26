#!/usr/bin/env python2
from __future__ import print_function

import sys
import urlparse

from typing import Any


def M(s):
    # type: (str) -> str
    """A multi-line string, with the closing quotes' indentation stripped.

    The text starts on the line after the opening quotes, and the closing
    quotes go on their own line.  Their indentation is removed from every
    line, so deeper lines keep the rest:

        f(M('''
            [Unit]
              two more spaces
            '''))                  -> '[Unit]\\n  two more spaces\\n'

    A line indented less than the closing quotes is an error: it would
    lose characters.

    Copied from shxa-admin/pglu/text.py.
    """
    if not s.startswith('\n'):
        raise AssertionError(
            'M(): start the text on the line after the quotes')
    lines = s[1:].split('\n')
    indent = lines.pop()  # the closing quotes' line: only spaces
    if indent.strip(' '):
        raise AssertionError('M(): put the closing quotes on their own line')
    out = []
    for line in lines:
        if line == '':
            out.append('')
        elif line.startswith(indent):
            out.append(line[len(indent):])
        else:
            raise AssertionError(
                'M(): %r is indented less than the closing quotes' % line)
    return '\n'.join(out) + '\n'


def log(msg, *args):
    # type: (str, Any) -> None
    if args:
        msg = msg % args
    print(msg, file=sys.stderr)


def IsRelativePath(url):
    # type: (str) -> bool
    """A relative-path reference in RFC 3986 section 4.2, like .. or a/b.html

    Not https://x, mailto:x, //host/x, /x, or #frag.
    """
    scheme, netloc, path, _, _ = urlparse.urlsplit(url)
    return (not scheme and not netloc and path != '' and
            not path.startswith('/'))
