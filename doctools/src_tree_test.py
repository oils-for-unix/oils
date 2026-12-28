#!/usr/bin/env python2
from __future__ import print_function

import cStringIO
import os
import shutil
import tempfile
import unittest

from doctools import src_tree  # module under test


def _Tsv(rows):
    return cStringIO.StringIO(''.join('\t'.join(row) + '\n' for row in rows))


class SrcTreeTest(unittest.TestCase):

    def testPlanCountsAndSumLines(self):
        root = src_tree.DirNode()
        n = src_tree.MakePlanTree(
            _Tsv([
                src_tree.PLAN_TSV_HEADER,
                ['README.md', '0'],
                ['a/x.py', '0'],
                ['a/b/big.py', '1'],
                ['a/b/name with spaces.sh', '0'],
            ]), root)
        self.assertEqual(4, n)

        n = src_tree.AddCounts(
            _Tsv([
                src_tree.COUNTS_TSV_HEADER,
                ['a/b/big.py', '5000', '4000'],
                ['README.md', '10', '7'],
                ['a/x.py', '100', '80'],
                ['a/b/name with spaces.sh', '3', '2'],
            ]), root)
        self.assertEqual(4, n)
        src_tree.SumLines(root)

        self.assertEqual(
            {
                'num_lines': 5000,
                'num_sig_lines': 4000,
                'raw': True
            }, root.dirs['a'].dirs['b'].files['big.py'])
        self.assertEqual(
            False,
            root.dirs['a'].dirs['b'].files['name with spaces.sh']['raw'])

        b = root.dirs['a'].dirs['b']
        self.assertEqual((5003, 4002), (b.num_lines, b.num_sig_lines))
        a = root.dirs['a']
        self.assertEqual((5103, 4082), (a.num_lines, a.num_sig_lines))
        self.assertEqual((5113, 4089), (root.num_lines, root.num_sig_lines))

    def testTsvErrors(self):
        root = src_tree.DirNode()
        # Old format with no header
        self.assertRaises(RuntimeError, src_tree.MakePlanTree,
                          cStringIO.StringIO('a/x.py lines=3\n'), root)
        # Missing a column
        self.assertRaises(RuntimeError, src_tree.MakePlanTree,
                          _Tsv([src_tree.PLAN_TSV_HEADER, ['a/x.py']]), root)

        src_tree.MakePlanTree(_Tsv([src_tree.PLAN_TSV_HEADER, ['a/x.py', '0']]),
                              root)
        # Not in the plan
        self.assertRaises(
            RuntimeError, src_tree.AddCounts,
            _Tsv([src_tree.COUNTS_TSV_HEADER, ['a/y.py', '3', '2']]), root)
        # Counted twice
        self.assertRaises(
            RuntimeError, src_tree.AddCounts,
            _Tsv([
                src_tree.COUNTS_TSV_HEADER, ['a/x.py', '3', '2'],
                ['a/x.py', '3', '2']
            ]), root)

    def testPlanTsv(self):
        tmp = tempfile.mkdtemp()
        try:
            small = os.path.join(tmp, 'small.py')
            big = os.path.join(tmp, 'big.py')
            with open(small, 'w') as f:
                f.write('x = 1\n')
            with open(big, 'w') as f:
                f.write('#' * (src_tree.MAX_RENDER_BYTES + 1))

            out_f = cStringIO.StringIO()
            src_tree.WritePlanTsv(cStringIO.StringIO(small + '\n' + big + '\n'),
                                  out_f)
        finally:
            shutil.rmtree(tmp)

        root = src_tree.DirNode()
        src_tree.MakePlanTree(cStringIO.StringIO(out_f.getvalue()), root)

        self.assertEqual({'raw': False}, src_tree.FileAttrs(root, small))
        self.assertEqual({'raw': True}, src_tree.FileAttrs(root, big))
        self.assertEqual(None, src_tree.FileAttrs(root, 'no/such/file'))


if __name__ == '__main__':
    unittest.main()
