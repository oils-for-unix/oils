#!/usr/bin/env python2
"""plan.py: Decide what to do with each file, before writing any pages.

(Written by Claude.)

Usage:
    plan.py WORK_DIR < manifest.txt

Reads a manifest of paths, relative to the current dir, and writes:

    WORK_DIR/plan.tsv         PLAN_TSV_HEADER: the action and language of each
                              file, so every page can be written with the
                              whole tree
    WORK_DIR/tasks/TASK.txt   the paths for each task, one per line.
                              src-tree.sh runs each task in its own process
"""
from __future__ import print_function

import fnmatch
import os
import sys

from typing import Dict, IO, Iterator, List, Tuple

# Source files bigger than this are copied, not highlighted, so the HTML
# isn't huge.
MAX_SOURCE_BYTES = 200 * 1000

IMAGE_EXTS = ('.png', '.jpg', '.jpeg')

HTML_EXTS = ('.html', '.htm')


def IsImage(path):
    # type: (str) -> bool
    return path.lower().endswith(IMAGE_EXTS)


def IsHtml(path):
    # type: (str) -> bool
    return path.lower().endswith(HTML_EXTS)


# What we do with each file.  The first rule that matches wins:
#
#   rule                action      we write                   links go to
#   index.html          index-html  a copy at index.html.html  X.html
#   *.html *.htm        other-html  a copy at X                X
#   *.png *.jpg *.jpeg  image       a copy at X, a page X.html X.html
#   > MAX_SOURCE_BYTES  big         a copy at X                X (raw link)
#   otherwise           highlight   a page X.html              X.html
#
# HTML is copied as it is, so you browse it like any other web page, without
# our top bar.  But the dir listing is index.html, so an index.html file is
# copied to index.html.html, like the page of any other file.
#
# "links go to" is src_tree_md.PAGE_SUFFIX.


def PlanAction(path, num_bytes):
    # type: (str, int) -> str
    """The action for a file, from the table above."""
    if os.path.basename(path) == 'index.html':
        return 'index-html'
    if IsHtml(path):
        return 'other-html'
    if IsImage(path):
        return 'image'
    if num_bytes > MAX_SOURCE_BYTES:
        return 'big'
    return 'highlight'


# The micro_syntax language of a file, like a shell 'case' statement: the
# first pattern that matches the lower-cased path wins, and * matches / too.
LANG_RULES = [
    # Plain text, since they can have invalid here docs.  TODO: make a style
    # for *.test.sh?
    ([
        '*/here-doc.test.sh', '*/posix.test.sh', '*/gold/complex-here-docs.sh',
        '*/07-unterminated-here-doc.sh'
    ], 'txt'),
    # TODO: Fix BUG in micro-syntax: $(( 1 << i )) is confused for here doc!
    (['*demo/sparse-array.sh'], 'txt'),
    (['*.cc', '*.c', '*.h'], 'cpp'),
    # pgen2 uses Python lexical syntax
    (['*.py', '*.pyi', '*.pgen2'], 'py'),
    ([
        '*.sh', '*.bash', '*.osh', '*.ysh', 'configure', 'install',
        'uninstall', '*.yenv', '*.ytab'
    ], 'shell'),
    (['*.asdl'], 'asdl'),
    (['*.r'], 'R'),
    (['*.js'], 'js'),
    (['*.css'], 'css'),
    (['*.md'], 'md'),
    (['*.yml'], 'yaml'),
    (['*.txt'], 'txt'),
]  # type: List[Tuple[List[str], str]]

# Not highlighted yet: *.mk, and *.re2c.txt, which should be renamed to .h


def Lang(path):
    # type: (str) -> str
    """The micro_syntax language of a file, from LANG_RULES."""
    lower = path.lower()
    for patterns, lang in LANG_RULES:
        for pat in patterns:
            if fnmatch.fnmatchcase(lower, pat):
                return lang
    return 'other'


# plan.tsv: what we do with each file, decided before highlighting, from its
# metadata.  Written by WritePlanTsv() and read by src_tree.MakePlanTree().
PLAN_TSV_HEADER = ['path', 'size', 'action', 'lang']


def Plan(in_f):
    # type: (IO[str]) -> Iterator[List[str]]
    """Read a manifest of paths, and yield a row of PLAN_TSV_HEADER for
    each."""
    for line in in_f:
        path = line.rstrip('\n')
        num_bytes = os.path.getsize(path)
        action = PlanAction(path, num_bytes)
        # micro_syntax doesn't read images
        lang = '-' if action == 'image' else Lang(path)
        yield [path, str(num_bytes), action, lang]


def WritePlanTsv(rows, out_f):
    # type: (List[List[str]], IO[str]) -> None
    print('\t'.join(PLAN_TSV_HEADER), file=out_f)
    for row in rows:
        print('\t'.join(row), file=out_f)


def TaskName(action, lang):
    # type: (str, str) -> str
    """Which task a file goes in.

    Every file but an image goes through micro_syntax, which counts its lines.
    """
    if action == 'image':
        return 'image'
    return 'micro-syntax-%s' % lang


def WriteTaskLists(rows, list_dir):
    # type: (List[List[str]], str) -> Dict[str, int]
    """Write list_dir/TASK.txt for each task, and return the number of paths
    in each."""
    paths = {}  # type: Dict[str, List[str]]
    for path, _, action, lang in rows:
        paths.setdefault(TaskName(action, lang), []).append(path)

    counts = {}  # type: Dict[str, int]
    for task in sorted(paths):
        with open(os.path.join(list_dir, task + '.txt'), 'w') as f:
            for path in paths[task]:
                print(path, file=f)
        counts[task] = len(paths[task])
    return counts


def main(argv):
    # type: (List[str]) -> None
    work_dir = argv[1]

    rows = list(Plan(sys.stdin))
    with open(os.path.join(work_dir, 'plan.tsv'), 'w') as f:
        WritePlanTsv(rows, f)

    list_dir = os.path.join(work_dir, 'tasks')
    if not os.path.isdir(list_dir):
        os.makedirs(list_dir)
    counts = WriteTaskLists(rows, list_dir)

    print('plan.py: %d files -> %s/plan.tsv' % (len(rows), work_dir),
          file=sys.stderr)
    for task in sorted(counts):
        print('%8d  %s/%s.txt' % (counts[task], list_dir, task),
              file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv)
