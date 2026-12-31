#!/usr/bin/env python2
"""src_tree.py: Publish a directory tree as HTML.

It has dir listings, source code highlighting with micro-syntax, and Markdown
rendering with cmark.

TODO:
- overview.html and for-translation.html should link to these files, not Github
"""
from __future__ import print_function

import json
import optparse
import os
import shutil
import sys

from typing import Any, Dict, IO, Iterator, List, Optional, Tuple

from doctools.util import log
from doctools import src_outline
from doctools import util
from doctools import src_tree_md
from doctools import html_head
from test import wild_report
from vendor import jsontemplate

T = jsontemplate.Template  # type: Any
MakeTemplateGroup = jsontemplate.MakeTemplateGroup  # type: Any

# CSS class .line has white-space: pre

# To avoid copy-paste problem, you could try the <div> solutions like this:
# https://gitlab.com/gitlab-examples/python-getting-started/-/blob/master/manage.py?ref_type=heads

# Note: we are compressing some stuff

SPEC_ROW_T = T("""\
<tr>
  <td class=num>{line_num}</td>
  <td id=L{line_num}>
    <span class="line {.section line_class}{@}{.end}">{line}</span>
  </td>
</tr>
""",
               default_formatter='html')


def DetectType(path):
    # type: (str) -> str
    # Most support moved to src-tree.sh and micro-syntax
    if path.endswith('.test.sh'):
        return 'spec'

    else:
        return 'other'


def SpecFiles(pairs, attrs_f):
    # type: (List[Tuple[str, str]], IO[str]) -> int
    """
    For *.test.sh - TODO: integrate this with the rest of src_tree.py / src-tree.sh
    """

    for i, (path, html_out) in enumerate(pairs):
        #log(path)

        try:
            os.makedirs(os.path.dirname(html_out))
        except OSError:
            pass

        with open(path) as in_f, open(html_out, 'w') as out_f:
            title = path

            # How deep are we?
            n = path.count('/') + 2
            base_dir = '/'.join(['..'] * n)

            #css_urls = ['%s/web/base.css' % base_dir, '%s/web/src-tree.css' % base_dir]
            css_urls = ['%s/web/src-tree.css' % base_dir]

            html_head.Write(out_f, title, css_urls=css_urls)

            out_f.write('''
      <body class="">
        <div id="home-link">
          <a href="https://github.com/oilshell/oil/blob/master/%s">View on Github</a>
          |
          <a href="/">oils.pub</a>
        </div>
        <table>
      ''' % path)

            file_type = DetectType(path)

            line_num = 1  # 1-based
            for line in in_f:
                if line.endswith('\n'):
                    line = line[:-1]

                # Write line numbers
                row = {'line_num': line_num, 'line': line}

                s = line.lstrip()

                if file_type == 'spec':
                    if s.startswith('####'):
                        row['line_class'] = 'spec-comment'
                    elif s.startswith('#'):
                        row['line_class'] = 'comm'

                out_f.write(SPEC_ROW_T.expand(row))

                line_num += 1

            # could be parsed by 'dirs'
            print('%s lines=%d' % (path, line_num), file=attrs_f)

            out_f.write('''
        </table>
      </body>
    </html>''')

    return i + 1


def ReadNetString(in_f):
    # type: (IO[str]) -> Optional[str]

    digits = []
    for i in xrange(10):  # up to 10 digits
        c = in_f.read(1)
        if c == '':
            return None  # EOF

        if c == ':':
            break

        if not c.isdigit():
            raise RuntimeError('Bad byte %r' % c)

        digits.append(c)

    if c != ':':
        raise RuntimeError('Expected colon, got %r' % c)

    n = int(''.join(digits))

    s = in_f.read(n)
    if len(s) != n:
        raise RuntimeError('Expected %d bytes, got %d' % (n, len(s)))

    c = in_f.read(1)
    if c != ',':
        raise RuntimeError('Expected comma, got %r' % c)

    return s


def ReadFragments(in_f):
    # type: (IO[str]) -> Iterator[Tuple[str, str, Dict[str, Any]]]
    while True:
        path = ReadNetString(in_f)
        if path is None:
            break

        html_frag = ReadNetString(in_f)
        if html_frag is None:
            raise RuntimeError('Expected 2nd record (HTML fragment)')

        s = ReadNetString(in_f)
        if s is None:
            raise RuntimeError('Expected 3rd record (file summary)')

        summary = json.loads(s)

        yield path, html_frag, summary


# Templates for every page
#
# PAGE_T is the shared layout: the <head>, and the top bar with the breadcrumb
# and links.  It expands the BODY template of its group: FILE_BODY_T or
# DIR_BODY_T.

# For Markdown, <span id="source"> is the :target that shows the source.  See
# web/src-tree.css.
PAGE_T = T("""\
<!DOCTYPE html>
<html>
  <head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{title}</title>
    {.repeated section css_urls}
    <link rel="stylesheet" type="text/css" href="{@|html-attr-value}" />
    {.end}
    {.repeated section js_urls}
    <script type="text/javascript" src="{@|html-attr-value}"></script>
    {.end}
  </head>
  <body>
    {.section is_markdown}
    <span id="source"></span>
    {.end}
    <div class="top-bar">
      {.template NAV}
      {.section sloc}
      <span class="sloc">{@} sloc</span>  {# dir pages}
      {.end}
      {.section links}
      <span id="home-link">
        {.repeated section @}
        <a href="{url|html-attr-value}">{anchor}</a>
        {.alternates with}
        |
        {.end}
      </span>
      {.end}
    </div>
    {.template BODY}
  </body>
</html>
""",
           default_formatter='html')

# A file is code, with an Outline sidebar if it has functions.  Markdown is
# rendered by default; #source, or a line like #L12, shows the source.
#
# On narrow screens, the Outline is a <details> under the top bar instead of a
# sidebar.  The CSS shows one or the other.
#
# - <details> is collapsible without JavaScript, and starts collapsed, so the
#   Outline doesn't push the content down on a phone.
# - <nav> marks a block of navigation links, and <aside> marks content beside
#   the main content.  They don't change the layout (we style them by class),
#   but they're "landmarks" for screen readers, and reader modes can skip them.
FILE_BODY_T = T("""\
{.section has_outline}
<details class="outline-top">
  <summary>Outline</summary>
  <nav class="outline-links">
    {.template OUTLINE}
  </nav>
</details>
{.end}
<div class="file-body{.section has_outline} with-outline{.end}">
  <main>
    {.section is_markdown}
    <div class="view-switch">
      <a class="view-rendered" href="#">Rendered</a> |
      <a class="view-source" href="#source">Source</a>
    </div>
    <div id="rendered-view" class="rendered">
      {rendered|raw}
    </div>
    <div id="source-view">
      {.template CODE}
    </div>
    {.or}
    {# Without an outline, the line counts go above the code}
    {.section has_outline}
    {.or}
    {.template COUNTS}
    {.end}
    {.template CODE}
    {.end}
  </main>
  {.section has_outline}
  <aside class="outline-side">
    <div class="outline-sticky">
      <div class="outline-title">Outline</div>
      <nav class="outline-links">
        {.template OUTLINE}
      </nav>
    </div>
  </aside>
  {.end}
</div>

{.define OUTLINE}
{# A page has one of these: Markdown headings, or code with line numbers}
{# The label is HTML, e.g. a Markdown heading with &amp;}
{.repeated section md_outline}
<a class="ind{indent}" href="#{frag_id|html-attr-value}">{label|raw}</a>
{.end}
{.section code_outline}
<table class="outline-table">
  {.repeated section @}
  <tr>
    <td class="num">{line_num}</td>
    <td><a class="ind{indent}" href="#L{line_num}">{label}</a></td>
  </tr>
  {.end}
</table>
{.end}
{# For Markdown, CSS shows the line counts only with the source}
{.template COUNTS}
{.end}

{.define COUNTS}
<div class="file-counts"> {num_lines} lines, {num_sig_lines} significant </div>
{.end}

{.define CODE}
<div class="code">
  <table>
    {rows|raw}
  </table>
</div>
{.end}
""",
                default_formatter='html')

# A dir has 2 pages, and VIEW_SWITCH_T links them:
#
#   index.html             Compact: dirs and files with their significant
#                          lines, then the README
#   _index_details.html    Details: tables you can sort, and no README
#
# The current view is bold text; the other is a link.
VIEW_SWITCH_T = T("""\
<div class="view-switch">
  {.section compact_url}
  <a href="{@|html-attr-value}">Compact</a>
  {.or}
  <span class="current">Compact</span>
  {.end}
  |
  {.section details_url}
  <a href="{@|html-attr-value}">Details</a>
  {.or}
  <span class="current">Details</span>
  {.end}
</div>
""",
                  default_formatter='html')

DIR_BODY_T = T("""\
<div class="dir-page">
{.template VIEW_SWITCH}
{.section dirs}
<h1>Dirs</h1>
<div class="listing">
  {.repeated section @}
  <div class="entry">
    <span class="count">{num_sig_lines}</span>
    <a href="{name|html-attr-value}/index.html">{name}/</a>
  </div>
  {.end}
</div>
{.end}

{.section files}
<h1>Files</h1>
<div class="listing">
  {.repeated section @}
  <div class="entry">
    <span class="count">{num_sig_lines}</span>
    {# A big raw file has no page, so its name isn't a link}
    {.section url}
    <a href="{@|html-attr-value}">{name}</a>
    {.or}
    <span class="name">{name}</span>
    <a class="raw-link" href="{name|html-attr-value}">raw</a>
    {.end}
  </div>
  {.end}
</div>
{.end}

{.section readme}
<div id="readme" class="rendered">
  <div id="readme-name">{name}</div>
  {.section rendered}
  {@|raw}
  {.end}
  {.section text}
  <pre>{@}</pre>
  {.end}
</div>
{.end}
</div>
""",
               default_formatter='html')

# An image's page shows it, with the same top bar as other pages.  The image
# is copied next to its page, as foo.png and foo.png.html.
IMAGE_BODY_T = T("""\
<div class="image-page">
  <img src="{name|html-attr-value}" alt="{name}">
</div>
""",
                 default_formatter='html')

# Sorted with web/table/table-sort.js, by clicking a heading.  The sort order
# is in the URL, like #t:files=1d.  Dir links stay in this view.
DETAILS_BODY_T = T("""\
<div class="dir-page">
{.template VIEW_SWITCH}
<div id="status"></div>  {# errors from table-sort.js}
<div class="dir-details">
{.section dirs}
<section>
<h1>Dirs</h1>
<table id="dirs" class="listing-table">
  <colgroup>  {# for table-sort.js}
    <col type="number">
    <col type="number">
    <col type="case-insensitive">
  </colgroup>
  <thead>
    <tr> <th class="count">Sig Lines</th> <th class="count">Bytes</th> <th>Name</th> </tr>
  </thead>
  <tbody>
  {.repeated section @}
  <tr>
    <td class="count">{num_sig_lines}</td>
    <td class="count">{num_bytes}</td>
    <td><a href="{name|html-attr-value}/_index_details.html">{name}/</a></td>
  </tr>
  {.end}
  </tbody>
</table>
</section>
{.end}

{.section files}
<section>
<h1>Files</h1>
<table id="files" class="listing-table">
  <colgroup>  {# for table-sort.js}
    <col type="number">
    <col type="number">
    <col type="case-insensitive">
  </colgroup>
  <thead>
    <tr> <th class="count">Sig Lines</th> <th class="count">Bytes</th> <th>Name</th> </tr>
  </thead>
  <tbody>
  {.repeated section @}
  <tr>
    <td class="count">{num_sig_lines}</td>
    <td class="count">{num_bytes}</td>
    <td>
      {.section url}
      <a href="{@|html-attr-value}">{name}</a>
      {.or}
      <span class="name">{name}</span>
      <a class="raw-link" href="{name|html-attr-value}">raw</a>
      {.end}
    </td>
  </tr>
  {.end}
  </tbody>
</table>
</section>
{.end}
</div>
</div>
""",
                     default_formatter='html')

FILE_GROUP = {'BODY': FILE_BODY_T, 'NAV': wild_report.NAV_TEMPLATE}
DIR_GROUP = {
    'BODY': DIR_BODY_T,
    'NAV': wild_report.NAV_TEMPLATE,
    'VIEW_SWITCH': VIEW_SWITCH_T
}
DETAILS_GROUP = {
    'BODY': DETAILS_BODY_T,
    'NAV': wild_report.NAV_TEMPLATE,
    'VIEW_SWITCH': VIEW_SWITCH_T
}
# expand(group=...) only applies to PAGE_T, so the bodies need this to find
# {.template VIEW_SWITCH}
MakeTemplateGroup({
    'DIR_BODY': DIR_BODY_T,
    'DETAILS_BODY': DETAILS_BODY_T,
    'VIEW_SWITCH': VIEW_SWITCH_T
})
IMAGE_GROUP = {'BODY': IMAGE_BODY_T, 'NAV': wild_report.NAV_TEMPLATE}


def _TopBarLinks(opts, relative_url_prefix, rel_path=None):
    # type: (Any, str, Optional[str]) -> List[Dict[str, str]]
    """Links to display in the top bar: Github source, home page, etc.

    Args:
      relative_url_prefix: relative URL of the root of the tree, like ../../
    """
    links = []  # type: List[Dict[str, str]]
    if rel_path is not None and opts.git_url:
        links.append({
            'url': opts.git_url % rel_path,
            'anchor': opts.git_anchor
        })
    if opts.nav_url:
        nav_url = opts.nav_url
        # Like --web-prefix, a relative path is relative to the root of the
        # tree.  Each page is at a different depth, so it needs a prefix.
        if util.IsRelativeUrl(nav_url):
            nav_url = relative_url_prefix + nav_url
        links.append({'url': nav_url, 'anchor': opts.nav_anchor})
    return links


def _WebUrls(opts, relative_url_prefix, names):
    # type: (Any, str, List[str]) -> List[str]
    """URLs of CSS or JS files in --web-prefix"""
    return [
        '%s%s/%s' % (relative_url_prefix, opts.web_prefix, name)
        for name in names
    ]


def _PageData(opts, title, rel_path, relative_url_prefix, css_names, is_file):
    # type: (Any, str, str, str, List[str], bool) -> Dict[str, Any]
    """Data for PAGE_T, which file and dir pages share."""
    return {
        'title':
        title,
        'css_urls': _WebUrls(opts, relative_url_prefix, css_names),
        'js_urls': [],
        # A file's last part isn't a link
        'nav':
        wild_report.MakeNav(rel_path,
                            root_name=opts.root_name,
                            offset=-1 if is_file else 0),
        'links':
        _TopBarLinks(opts,
                     relative_url_prefix,
                     rel_path=rel_path if is_file else None),
    }


def _WriteFilePage(rel_path, html_frag, summary, root_node, opts, out_f):
    # type: (str, str, Dict[str, Any], DirNode, Any, IO[str]) -> None
    relative_url_prefix = '../' * rel_path.count('/')  # How deep are we?
    is_markdown = rel_path.endswith('.md')

    css_names = ['src-tree.css']
    # For {.define OUTLINE}.  A Markdown page links to #heading, and code
    # links to #L12.
    md_outline = []  # type: List[Dict[str, Any]]
    code_outline = []  # type: List[Dict[str, Any]]
    rendered = ''
    if is_markdown:
        css_names.append('src-tree-md.css')
        # Links in the doc need the whole tree, to know where each link goes
        rendered, headings = src_tree_md.Render(
            rel_path,
            root_node,
            convert_pipe_tables=opts.convert_pipe_tables,
            insert_toc=False)
        md_outline = [{
            'indent': indent,
            'label': label,
            'frag_id': frag_id
        } for indent, label, frag_id in headings]
    else:
        with open(rel_path) as f:
            defs = src_outline.SourceCodeOutline(rel_path, f.readlines())
        code_outline = [{
            'indent': indent,
            'label': label,
            'line_num': line_num
        } for indent, label, line_num in defs]

    data = _PageData(opts, rel_path, rel_path, relative_url_prefix, css_names,
                     True)
    data.update({
        'is_markdown': is_markdown,
        'has_outline': is_markdown or bool(code_outline),
        'code_outline': code_outline,
        'rows': html_frag,
        'num_lines': summary['num_lines'],
        'num_sig_lines': summary['num_sig_lines'],
        'rendered': rendered,
        'md_outline': md_outline,
    })
    out_f.write(PAGE_T.expand(data, group=FILE_GROUP))


def _MakeParentDir(path):
    # type: (str) -> None
    try:
        os.makedirs(os.path.dirname(path))
    except OSError:
        pass  # it exists


def WriteFilePages(in_f, out_dir, root_node, opts, counts_f=sys.stdout):
    # type: (IO[str], str, DirNode, Any, IO[str]) -> None
    """Write a page for each file, and a row of COUNTS_TSV_HEADER for each.

    root_node is from plan.tsv: MakePlanTree()
    """
    i = 0
    for rel_path, html_frag, summary in ReadFragments(in_f):
        attrs = FileAttrs(root_node, rel_path)
        if attrs is None:
            raise RuntimeError('%r has no row in plan.tsv' % rel_path)
        action = attrs['action']
        if action == 'highlight':
            html_out = os.path.join(out_dir, rel_path + '.html')
            _MakeParentDir(html_out)
            with open(html_out, 'w') as out_f:
                _WriteFilePage(rel_path, html_frag, summary, root_node, opts,
                               out_f)
            i += 1
        elif action == 'index-html':
            html_out = os.path.join(out_dir, rel_path + '.html')
            _MakeParentDir(html_out)
            shutil.copyfile(rel_path, html_out)
            i += 1
        elif action in ('other-html', 'big'):
            out_path = os.path.join(out_dir, rel_path)
            _MakeParentDir(out_path)
            shutil.copyfile(rel_path, out_path)
            if action == 'big':
                log('Copied %s -> %s, %.1f KB', rel_path, out_path,
                    float(attrs['num_bytes']) / 1000)
        else:
            # Images go to WriteImagePages()
            raise RuntimeError('%r: unexpected action %r' % (rel_path, action))

        # AddCounts() reads this, so WriteDirPages() can show line counts
        row = [
            rel_path,
            str(summary['num_lines']),
            str(summary['num_sig_lines']),
        ]
        print('\t'.join(row), file=counts_f)

    log('Wrote %d file pages', i)


def WriteImagePages(in_f, out_dir, opts, counts_f=sys.stdout):
    # type: (IO[str], str, Any, IO[str]) -> None
    """Copy each image on in_f, write a page that shows it, and a row of
    COUNTS_TSV_HEADER with 0 lines.

    micro_syntax doesn't read images, so this replaces WriteFilePages() for
    them.
    """
    i = 0
    for line in in_f:
        rel_path = line.rstrip('\n')
        out_path = os.path.join(out_dir, rel_path)
        _MakeParentDir(out_path)
        shutil.copyfile(rel_path, out_path)

        data = _PageData(opts, rel_path, rel_path,
                         '../' * rel_path.count('/'), ['src-tree.css'], True)
        data['name'] = os.path.basename(rel_path)
        with open(out_path + '.html', 'w') as out_f:
            out_f.write(PAGE_T.expand(data, group=IMAGE_GROUP))
        i += 1

        print('\t'.join([rel_path, '0', '0']), file=counts_f)

    log('Wrote %d image pages', i)


class DirNode:
    """Entry in the file system tree.

    Similar to test/wild_report.py
    """

    def __init__(self):
        # type: () -> None
        # filename -> attrs dict, from MakePlanTree()
        self.files = {}  # type: Dict[str, Dict[str, Any]]
        self.dirs = {}  # type: Dict[str, DirNode]

        # Totals for the whole subtree, from SumLines()
        self.num_lines = 0
        self.num_sig_lines = 0
        self.num_bytes = 0


def DebugPrint(node, indent=0):
    # type: (DirNode, int) -> None
    """Pretty-print our tree data structure."""
    ind = indent * '    '
    #print('FILES', node.files.keys())
    for name in node.files:
        print('%s%s - %s' % (ind, name, node.files[name]))

    for name, child in node.dirs.iteritems():
        print('%s%s/ - %d lines, %d significant' %
              (ind, name, child.num_lines, child.num_sig_lines))
        DebugPrint(child, indent=indent + 1)


def UpdateNodes(node, path_parts, attrs):
    # type: (DirNode, List[str], Dict[str, Any]) -> None
    """Similar to test/wild_report.py."""

    first = path_parts[0]
    rest = path_parts[1:]

    if rest:  # update an intermediate node
        if first in node.dirs:
            child = node.dirs[first]
        else:
            child = DirNode()
            node.dirs[first] = child

        UpdateNodes(child, rest, attrs)

    else:
        # leaf node
        node.files[first] = attrs


def FileAttrs(root_node, rel_path):
    # type: (DirNode, str) -> Optional[Dict[str, Any]]
    """The attrs of a file in the tree, or None if it's not there."""
    parts = rel_path.split('/')
    node = root_node
    for name in parts[:-1]:
        node = node.dirs.get(name)
        if node is None:
            return None
    return node.files.get(parts[-1])


# Source files bigger than this are copied, not highlighted, so the HTML
# isn't huge.
MAX_SOURCE_BYTES = 200 * 1000

# src-tree.sh classify sends the same extensions to WriteImagePages()
IMAGE_EXTS = ('.png', '.jpg', '.jpeg')

HTML_EXTS = ('.html', '.htm')


def IsImage(path):
    # type: (str) -> bool
    return path.lower().endswith(IMAGE_EXTS)


def IsHtml(path):
    # type: (str) -> bool
    return path.lower().endswith(HTML_EXTS)

# plan.tsv: what we do with each file, decided before highlighting, from its
# metadata.  Written by WritePlanTsv() and read by MakePlanTree().
PLAN_TSV_HEADER = ['path', 'size', 'action']

# counts.tsv: what micro_syntax measured in each file.  Written by
# WriteFilePages() and read by AddCounts().
COUNTS_TSV_HEADER = ['path', 'num_lines', 'num_sig_lines']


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
# "links go to" is src_tree_md.PAGE_SUFFIX.  We decide before highlighting,
# so every page can be written with the whole tree.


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


def WritePlanTsv(in_f, out_f):
    # type: (IO[str], IO[str]) -> None
    """Read a manifest of paths, and write plan.tsv: the action for each."""
    print('\t'.join(PLAN_TSV_HEADER), file=out_f)
    for line in in_f:
        path = line.rstrip('\n')
        num_bytes = os.path.getsize(path)
        row = [path, str(num_bytes), PlanAction(path, num_bytes)]
        print('\t'.join(row), file=out_f)


def _ReadTsv(in_f, header):
    # type: (IO[str], List[str]) -> Iterator[List[str]]
    """Check the header of a TSV file, and yield its rows."""
    actual = in_f.readline().rstrip('\n').split('\t')
    if actual != header:
        raise RuntimeError('Expected header %s, got %s' % (header, actual))

    for line in in_f:
        row = line.rstrip('\n').split('\t')
        if len(row) != len(header):
            raise RuntimeError('Expected %d columns: %r' % (len(header), line))
        yield row


def MakePlanTree(in_f, root_node):
    # type: (IO[str], DirNode) -> int
    """Read plan.tsv into a tree of DirNode, and return the number of files.

    Each file's attrs are like {'action': 'highlight', 'num_bytes': 123}.
    Dirs that have no files aren't in the tree.
    """
    n = 0
    for path, size, action in _ReadTsv(in_f, PLAN_TSV_HEADER):
        UpdateNodes(root_node, path.split('/'), {
            'action': action,
            'num_bytes': int(size)
        })
        n += 1
    return n


def AddCounts(in_f, root_node):
    # type: (IO[str], DirNode) -> int
    """Add counts.tsv to the attrs of the files in the tree, after MakePlanTree().

    Returns the number of rows.  Each file's attrs then look like {'action':
    'highlight', 'num_bytes': 123, 'num_lines': 345, 'num_sig_lines': 200}.
    """
    n = 0
    for path, num_lines, num_sig_lines in _ReadTsv(in_f, COUNTS_TSV_HEADER):
        attrs = FileAttrs(root_node, path)
        if attrs is None:
            raise RuntimeError('%r has no row in plan.tsv' % path)
        if 'num_lines' in attrs:
            raise RuntimeError('%r has 2 rows in counts.tsv' % path)
        attrs['num_lines'] = int(num_lines)
        attrs['num_sig_lines'] = int(num_sig_lines)
        n += 1
    return n


def SumLines(node):
    # type: (DirNode) -> None
    """Set the line and byte totals of each dir in the tree, after
    AddCounts()."""
    for attrs in node.files.itervalues():
        node.num_lines += attrs['num_lines']
        node.num_sig_lines += attrs['num_sig_lines']
        node.num_bytes += attrs['num_bytes']

    for child in node.dirs.itervalues():
        SumLines(child)
        node.num_lines += child.num_lines
        node.num_sig_lines += child.num_sig_lines
        node.num_bytes += child.num_bytes


def ReadmeName(node):
    # type: (DirNode) -> Optional[str]
    """README.md, README.txt, or README, if the dir has one."""
    for name in ['README.md', 'README.txt', 'README']:
        attrs = node.files.get(name)
        if attrs is not None and attrs['action'] == 'highlight':
            return name
    return None


def ReadmeData(node, rel_dir, root_node, opts):
    # type: (DirNode, str, DirNode, Any) -> Optional[Dict[str, Any]]
    """A dir's README.md, README.txt, or README, for DIR_BODY_T."""
    name = ReadmeName(node)
    if name is None:
        return None

    path = os.path.join(rel_dir, name)
    data = {
        'name': name,
        'rendered': None,
        'text': None
    }  # type: Dict[str, Any]
    if name.endswith('.md'):
        # The README's own page has an outline, so link to it instead of
        # inserting a TOC here
        data['rendered'], _ = src_tree_md.Render(
            path,
            root_node,
            convert_pipe_tables=opts.convert_pipe_tables,
            insert_toc=False,
            toc_link=name + '.html')
    else:
        with open(path) as f:
            data['text'] = f.read()
    return data


def _Count(n):
    # type: (int) -> str
    """A line count for a listing, like 12,345"""
    return '{:,}'.format(n)


def WriteDirPages(node,
                  out_dir,
                  opts,
                  root_node,
                  rel_path='',
                  relative_url_prefix=''):
    # type: (DirNode, str, Any, DirNode, str, str) -> None
    #log('WriteDirectory %s %s %s', out_dir, rel_path, relative_url_prefix)

    files = []
    for name in sorted(node.files):
        attrs = node.files[name]

        # The name links to the file's page.  A big file, e.g. match.re2c.h
        # or syntax_asdl.py, has no page, so there's a raw link instead.
        action = attrs['action']
        if action == 'big':
            url = None  # type: Optional[str]
        else:
            url = name + src_tree_md.PAGE_SUFFIX[action]
        files.append({
            'name': name,
            'url': url,
            'num_sig_lines': _Count(attrs['num_sig_lines']),
            'num_bytes': _Count(attrs['num_bytes']),
        })

    dirs = []
    for name in sorted(node.dirs):
        child = node.dirs[name]
        dirs.append({
            'name': name,
            'num_sig_lines': _Count(child.num_sig_lines),
            'num_bytes': _Count(child.num_bytes),
        })

    css_names = ['base.css', 'src-tree.css']
    if ReadmeName(node) is not None:
        css_names.append('src-tree-md.css')

    # Compact: index.html
    data = _PageData(opts, '%s - Listing' % rel_path, rel_path,
                     relative_url_prefix, css_names, False)
    data.update({
        'dirs': dirs,
        'files': files,
        'sloc': _Count(node.num_sig_lines),
        'readme': ReadmeData(node, rel_path, root_node, opts),
        'compact_url': None,
        'details_url': '_index_details.html',
    })
    with open(os.path.join(out_dir, 'index.html'), 'w') as f:
        f.write(PAGE_T.expand(data, group=DIR_GROUP))

    # Details: _index_details.html, which has no README
    data = _PageData(opts, '%s - Details' % rel_path, rel_path,
                     relative_url_prefix, ['base.css', 'src-tree.css'], False)
    data.update({
        'dirs': dirs,
        'files': files,
        'sloc': _Count(node.num_sig_lines),
        'js_urls': _WebUrls(opts, relative_url_prefix,
                            ['ajax.js', 'table/table-sort.js', 'src-tree.js']),
        'compact_url': 'index.html',
        'details_url': None,
    })
    with open(os.path.join(out_dir, '_index_details.html'), 'w') as f:
        f.write(PAGE_T.expand(data, group=DETAILS_GROUP))

    # Recursive
    for name, child in node.dirs.iteritems():
        child_out = os.path.join(out_dir, name)
        child_rel = os.path.join(rel_path, name)
        child_prefix = relative_url_prefix + '../'
        WriteDirPages(child,
                      child_out,
                      opts,
                      root_node,
                      rel_path=child_rel,
                      relative_url_prefix=child_prefix)


def Options():
    # type: () -> optparse.OptionParser
    """Returns an option parser instance.

    The flags say how the tree links to things outside it.

    The defaults are for the Oils release, where the tree is
    release/$VERSION/pub/src-tree.wwz, and CSS is in release/$VERSION/web.
    """
    p = optparse.OptionParser('src_tree.py [options] ACTION ARG...')
    p.add_option('--web-prefix',
                 default='../../web',
                 help='Dir with base.css and src-tree.css, relative to the '
                 'root of the tree')
    p.add_option('--root-name',
                 default='OILS',
                 help='Name of the root dir in breadcrumbs')
    p.add_option('--convert-pipe-tables',
                 action='store_true',
                 default=False,
                 help='Convert pipe tables like | a | b | in Markdown '
                 '(doctools/pipe_table_compat.py)')

    p.add_option('--git-url',
                 default='https://github.com/oilshell/oil/blob/master/%s',
                 help='URL of a file in the repo; %s is its path.  Empty for '
                 'no link')
    p.add_option('--git-anchor',
                 default='View on Github',
                 help='Anchor text of the --git-url link')

    p.add_option('--nav-url',
                 default='/',
                 help='Link at the top right of every page.  A relative URL '
                 'is relative to the root of the tree, e.g. .. for the dir '
                 'containing it.  Empty for no link')
    p.add_option('--nav-anchor',
                 default='oils.pub',
                 help='Anchor text of the --nav-url link')
    return p


def main(argv):
    # type: (List[str]) -> None
    o = Options()
    opts, argv = o.parse_args(argv)

    action = argv[1]

    if action == 'spec-files':
        # Policy for _tmp/spec/osh-minimal/foo.test.html
        # This just changes the HTML names?

        out_dir = argv[2]
        spec_names = argv[3:]

        pairs = []
        for name in spec_names:
            src = 'spec/%s.test.sh' % name
            html_out = os.path.join(out_dir, '%s.test.html' % name)
            pairs.append((src, html_out))

        attrs_f = sys.stdout
        n = SpecFiles(pairs, attrs_f)
        log('%s: Wrote %d HTML files -> %s', os.path.basename(sys.argv[0]), n,
            out_dir)

    elif action == 'smoosh-file':
        # TODO: Should fold this generated code into the source tree, and run in CI

        in_path = argv[2]
        out_path = argv[3]
        pairs = [(in_path, out_path)]

        attrs_f = sys.stdout
        n = SpecFiles(pairs, attrs_f)
        log('%s: %s -> %s', os.path.basename(sys.argv[0]), in_path, out_path)

    elif action == 'plan':
        # stdin: manifest.txt, stdout: plan.tsv
        WritePlanTsv(sys.stdin, sys.stdout)

    elif action == 'print-counts-header':
        # Before the rows that write-file-pages prints
        print('\t'.join(COUNTS_TSV_HEADER))

    elif action == 'write-file-pages':

        # stdin: micro_syntax fragments, stdout: rows of counts.tsv
        plan_tsv = argv[2]
        out_dir = argv[3]

        root_node = DirNode()
        with open(plan_tsv) as f:
            MakePlanTree(f, root_node)

        WriteFilePages(sys.stdin, out_dir, root_node, opts)

    elif action == 'write-image-pages':
        # stdin: paths of images, stdout: rows of counts.tsv
        out_dir = argv[2]
        WriteImagePages(sys.stdin, out_dir, opts)

    elif action == 'write-dir-pages':
        plan_tsv = argv[2]
        counts_tsv = argv[3]
        out_dir = argv[4]

        root_node = DirNode()
        with open(plan_tsv) as f:
            num_files = MakePlanTree(f, root_node)
        with open(counts_tsv) as f:
            num_counted = AddCounts(f, root_node)
        # micro_syntax counts every file, even big ones
        if num_counted != num_files:
            raise RuntimeError('plan.tsv has %d files, but counts.tsv has %d' %
                               (num_files, num_counted))
        SumLines(root_node)

        if 0:
            DebugPrint(root_node)

        WriteDirPages(root_node, out_dir, opts, root_node)

    else:
        raise RuntimeError('Invalid action %r' % action)


if __name__ == '__main__':
    main(sys.argv)
