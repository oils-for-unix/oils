#!/usr/bin/env python2
from __future__ import print_function

import cStringIO
import sys
import unittest

from data_lang import htm8
from doctools import oils_doc  # module under test
from doctools.util import M

with open('data_lang/testdata/hello.htm8') as f:
    TEST_HTML = f.read()


class OilsDocTest(unittest.TestCase):

    def testTopicCssClass(self):
        # type: () -> None

        CASES = [
            ('language-chapter-links-expr-lang', True),
            ('language-chapter-links-expr-lang_56', True),
        ]

        for s, matches in CASES:
            m = oils_doc.CSS_CLASS_RE.match(s)
            print(m.groups())

    def testExpandLinks(self):
        # type: () -> None
        """
        <a href="$xref:bash">bash</a>
        ->
        <a href="/cross-ref?tag=bash#bash">

        NOTE: THIs could really be done with a ref like <a.*href="(.*)">
        But we're testing it
        """
        h = oils_doc.ExpandLinks(TEST_HTML)
        self.assert_('/blog/tags.html' in h, h)

        h = oils_doc.ExpandLinks('<a href="$xref:bash">')
        self.assertEqual('<a href="/cross-ref.html?tag=bash#bash">', h)

    def testShPrompt(self):
        # type: () -> None
        r = oils_doc._PROMPT_LINE_RE
        line = 'oil$ ls -l&lt;TAB&gt;  # comment'
        m = r.match(line)

        if 0:
            print(m.groups())
            print(m.group(2))
            print(m.end(2))

        plugin = oils_doc.ShPromptPlugin(line, 0, len(line))
        out = htm8.Output(line, sys.stdout)
        plugin.PrintHighlighted(out)

    def testHighlightCode(self):
        # type: () -> None
        # data_lang/testdata/hello.htm8 has the language-sh-prompt

        h = oils_doc.HighlightCode(TEST_HTML, None)
        self.assert_('<span class="sh-prompt">' in h, h)
        #print(h)

    def testSimpleHighlightCode(self):
        # type: () -> None
        """For test/shell-vs-shell.sh, which isn't part of the doc build."""
        h = oils_doc.SimpleHighlightCode(
            M('''
            <p>hi</p>
            <pre>
            $ echo hi &gt; out.txt  # comment
            hi
            </pre>
            <pre><code>x</code></pre>
            '''))
        self.assertEqual(
            M('''
            <p>hi</p>
            <pre>
            <span class="sh-prompt">$</span> <span class="sh-command">echo hi &gt; out.txt</span>  <span class="sh-comment"># comment</span>
            hi
            </pre>
            <pre><code>x</code></pre>
            '''), h)

    def testPygmentsPlugin(self):
        # type: () -> None
        # TODO: Doesn't pass on Travis because pygments isn't there
        # use virtualenv or something?
        return

        HTML = '''
<pre><code class="language-sh">
  echo hi &gt; out.txt
</code></pre>
    '''
        h = oils_doc.HighlightCode(HTML, None)

        # assert there's no double escaping
        self.assert_('hi &gt; out.txt' in h, h)
        #print(h)


class FindPreBlocksTest(unittest.TestCase):

    def testFindPreBlocks(self):
        # type: () -> None
        h = M('''
        <pre>plain</pre>
        <pre><code>one</code></pre>
        <pre><code class="language-sh">two</code>
        </pre>
        ''')
        blocks = oils_doc.FindPreBlocks(h)
        self.assertEqual(3, len(blocks))

        b = blocks[0]
        self.assertEqual('<pre>plain</pre>', h[b.pre_start:b.pre_end])
        self.assertEqual(-1, b.code_start)

        b = blocks[1]
        self.assertEqual('one', h[b.code_start:b.code_end])
        self.assertEqual(None, b.css_class)
        self.assertEqual(True, b.only_code)

        b = blocks[2]
        self.assertEqual('two', h[b.code_start:b.code_end])
        self.assertEqual('language-sh', b.css_class)
        self.assertEqual(False, b.only_code)  # whitespace before </pre>
        self.assertEqual('</pre>', h[b.pre_end - 6:b.pre_end])

    def testExtractCode(self):
        # type: () -> None
        h = M('''
        <pre><code>echo &lt;hi&gt;</code></pre>
        <pre><code class="language-ysh">skipped</code></pre>
        <pre><code>ls</code></pre>
        ''')
        f = cStringIO.StringIO()
        oils_doc.ExtractCode(h, f)
        self.assertEqual(
            M('''
        # block 0
        echo <hi>
        # block 1
        ls
        '''), f.getvalue())


if __name__ == '__main__':
    unittest.main()
