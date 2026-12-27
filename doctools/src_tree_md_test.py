#!/usr/bin/env python2
from __future__ import print_function

import cStringIO
import unittest

from doctools import src_tree
from doctools import src_tree_md  # module under test
from doctools.util import M


class SrcTreeMdTest(unittest.TestCase):

    def testFixHrefs(self):
        files_tsv = ''.join(
            '\t'.join(row) + '\n' for row in [
                src_tree.FILES_TSV_HEADER,
                ['pglu/plan.py', '10', '8', '0'],
                ['pglu/big.md', '5000', '4000', '1'],
                ['doc/pglu/README.md', '3', '2', '0'],
                ['pglu/a b.py', '1', '1', '0'],
                ['pglu/c/a:b.py', '1', '1', '0'],
            ])
        root = src_tree.DirNode()
        src_tree.MakeTree(cStringIO.StringIO(files_tsv), root)

        for href, expected in [
            ('plan.py', 'plan.py.html'),
            ('plan.py#L3', 'plan.py.html#L3'),
            ('big.md', 'big.md'),  # raw file
            ('../doc/pglu/', '../doc/pglu/index.html'),
            ('../doc/pglu', '../doc/pglu/index.html'),
            ('../doc/pglu/README.md', '../doc/pglu/README.md.html'),
            ('./', './index.html'),
            ('missing.py', 'missing.py'),  # not in the tree
            ('../../outside', '../../outside'),
            ('https://example.com/a.py', 'https://example.com/a.py'),
            ('#section', '#section'),
                # The ?query and #frag are kept
            ('plan.py?x=1#L3', 'plan.py.html?x=1#L3'),
                # Percent-encoded
            ('a%20b.py', 'a%20b.py.html'),
                # A : after the first / isn't a scheme
            ('c/a:b.py', 'c/a:b.py.html'),
                # Absolute paths aren't in the tree
            ('/pglu/plan.py', '/pglu/plan.py'),
            ('mailto:a@example.com', 'mailto:a@example.com'),
        ]:
            html = '<a href="%s">x</a>' % href
            actual = src_tree_md.FixHrefs(html, 'pglu', root)
            self.assertEqual('<a href="%s">x</a>' % expected, actual, href)

        # Only the href of <a> tags is changed
        for html, expected in [
            ("<a class=x href='plan.py'>x</a>",
             "<a class=x href='plan.py.html'>x</a>"),
            ('<link href="plan.py">', '<link href="plan.py">'),
            ('<a data-href="plan.py">x</a>', '<a data-href="plan.py">x</a>'),
            ('<code>href="plan.py"</code>', '<code>href="plan.py"</code>'),
        ]:
            actual = src_tree_md.FixHrefs(html, 'pglu', root)
            self.assertEqual(expected, actual, html)

    def testFrontMatterTable(self):
        self.assertEqual('', src_tree_md.FrontMatterTable([]))
        self.assertEqual(
            M('''
            <table class="front-matter">
              <thead>
                <tr>
                  <th>title</th>
                  <th>x</th>
                </tr>
              </thead>
              <tr>
                <td>A &amp; B</td>
                <td>1</td>
              </tr>
            </table>
            '''), src_tree_md.FrontMatterTable([('title', 'A & B'),
                                                ('x', '1')]))


if __name__ == '__main__':
    unittest.main()
