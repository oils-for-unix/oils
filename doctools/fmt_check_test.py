#!/usr/bin/env python2
from __future__ import print_function

import unittest

from doctools import fmt_check  # module under test
from doctools.util import M


class FmtCheckTest(unittest.TestCase):

    def testOk(self):
        # type: () -> None
        h = M('''
        <p>See <code>`echo hi`</code></p>
        <pre>a `backtick` in a block</pre>
        <p>line<br>break</p>
        ''')
        self.assertEqual(False, fmt_check.CheckBackticks('ok.html', h))

    def testStrayBacktick(self):
        # type: () -> None
        h = M('''
        <h2>title</h2>
        <p>a stray ` here</p>
        ''')
        self.assertEqual(True, fmt_check.CheckBackticks('bad.html', h))

        h = '<ul><li>ok `</li></ul> <a href="x">bad `</a>'
        self.assertEqual(True, fmt_check.CheckBackticks('bad.html', h))


if __name__ == '__main__':
    unittest.main()
