#!/usr/bin/env python2
"""plan_test.py: Tests for plan.py

(Written by Claude.)
"""
from __future__ import print_function

import os
import shutil
import tempfile
import unittest

from hufs import plan  # module under test


class PlanTest(unittest.TestCase):

    def testLang(self):
        for path, expected in [
            ('osh/cmd_eval.py', 'py'),
            ('ysh/grammar.pgen2', 'py'),
            ('cpp/core.cc', 'cpp'),
            ('mycpp/gc_obj.H', 'cpp'),  # lower-cased
            ('benchmarks/report.R', 'R'),
            ('build/dev.sh', 'shell'),
            ('configure', 'shell'),
            ('a/configure', 'other'),  # the pattern matches the whole path
            ('spec/here-doc.test.sh', 'txt'),  # rules are in order
            ('here-doc.test.sh', 'shell'),  # */ needs a dir
            ('demo/sparse-array.sh', 'txt'),
            ('doc/ref/index.md', 'md'),
            ('web/table/table-sort.js', 'js'),
            ('Makefile', 'other'),
            ('oils.png', 'other'),
        ]:
            self.assertEqual(expected, plan.Lang(path), path)

    def testWorkLists(self):
        rows = [
            ['a.py', '10', 'highlight', 'py'],
            ['b.png', '20', 'image', '-'],
            ['c.py', '300000', 'big', 'py'],
            ['index.html', '30', 'index-html', 'other'],
        ]
        tmp = tempfile.mkdtemp()
        try:
            counts = plan.WriteWorkLists(rows, tmp)
            names = sorted(os.listdir(tmp))
            with open(os.path.join(tmp, 'micro-syntax-py.txt')) as f:
                py_paths = f.read()
        finally:
            shutil.rmtree(tmp)

        self.assertEqual(
            {
                'image': 1,
                'micro-syntax-other': 1,
                'micro-syntax-py': 2
            }, counts)
        self.assertEqual([
            'image.txt', 'micro-syntax-other.txt', 'micro-syntax-py.txt'
        ], names)
        self.assertEqual('a.py\nc.py\n', py_paths)


if __name__ == '__main__':
    unittest.main()
