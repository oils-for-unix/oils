#!/usr/bin/env python2
"""src_tree.py: Publish a directory tree as HTML.

It has dir listings, source code highlighting with micro-syntax, and Markdown
rendering with cmark.

TODO:
- recursive subtree stats, like ncdu
- overview.html and for-translation.html should link to these files, not Github
"""
from __future__ import print_function

import json
import optparse
import os
import shutil
import sys

from vendor.typing import Any, Dict, IO, List, Optional, Tuple

from doctools.util import log
from doctools import src_outline
from doctools import util
from doctools import src_tree_md
from doctools import html_head
from test import wild_report
from vendor import jsontemplate

T = jsontemplate.Template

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
    # Most support moved to src-tree.sh and micro-syntax
    if path.endswith('.test.sh'):
        return 'spec'

    else:
        return 'other'


def SpecFiles(pairs, attrs_f):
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
    # type: (IO[str]) -> str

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
  </head>
  <body>
    {.section is_markdown}
    <span id="source"></span>
    {.end}
    <div class="top-bar">
      {.template NAV}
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

# For Markdown, _WriteFilePage() leaves these slots for WriteDirsHtml() to fill
# in, because rendering links needs the whole tree.
OUTLINE_SLOT = '<!-- src-tree: outline -->'
RENDERED_SLOT = '<!-- src-tree: rendered -->'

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
      {rendered_slot|raw}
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
{.section is_markdown}
{outline_slot|raw}
{.or}
<table class="outline-table">
  {.repeated section code_outline}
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

# A dir lists its dirs and files, and shows its README
DIR_BODY_T = T("""\
{.section dirs}
<h1>Dirs</h1>
<div id="dirs" class="listing">
  {.repeated section @}
  <a href="{name|html-attr-value}/index.html">{name}/</a> <br/>
  {.end}
</div>
{.end}

{.section files}
<h1>Files</h1>
<div id="files" class="listing">
  {.repeated section @}
  <a href="{url|html-attr-value}">{anchor}</a> <br/>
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
""",
               default_formatter='html')

FILE_GROUP = {'BODY': FILE_BODY_T, 'NAV': wild_report.NAV_TEMPLATE}
DIR_GROUP = {'BODY': DIR_BODY_T, 'NAV': wild_report.NAV_TEMPLATE}

# For FillFilePages().  The label is HTML, e.g. a Markdown heading with &amp;
OUTLINE_T = T("""\
{.repeated section items}
<a class="ind{indent}" href="#{frag_id|html-attr-value}">{label|raw}</a>
{.end}
""",
              default_formatter='html')


def _OutlineHtml(outline):
    # type: (List[Tuple[int, str, str]]) -> str
    """The outline of a Markdown page, from src_outline.DocumentOutline()"""
    items = [{
        'indent': indent,
        'label': label,
        'frag_id': frag_id
    } for indent, label, frag_id in outline]
    return OUTLINE_T.expand({'items': items})


def _CodeOutlineItems(outline):
    # type: (List[Tuple[int, str, int]]) -> List[Dict[str, Any]]
    """For FILE_BODY_T, from src_outline.SourceCodeOutline().

    It links to #L12.
    """
    return [{
        'indent': indent,
        'label': label,
        'line_num': line_num
    } for indent, label, line_num in outline]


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


def _PageData(opts, title, rel_path, relative_url_prefix, css_names, is_file):
    # type: (Any, str, str, str, List[str], bool) -> Dict[str, Any]
    """Data for PAGE_T, which file and dir pages share."""
    return {
        'title':
        title,
        'css_urls': [
            '%s%s/%s' % (relative_url_prefix, opts.web_prefix, name)
            for name in css_names
        ],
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


def _WriteFilePage(rel_path, html_frag, summary, opts, out_f):
    # type: (str, str, Dict[str, Any], Any, IO[str]) -> None
    relative_url_prefix = '../' * rel_path.count('/')  # How deep are we?
    is_markdown = rel_path.endswith('.md')

    css_names = ['src-tree.css']
    code_outline = []  # type: List[Tuple[int, str, int]]
    if is_markdown:
        css_names.append('src-tree-md.css')
    else:
        with open(rel_path) as f:
            code_outline = src_outline.SourceCodeOutline(
                rel_path, f.readlines())

    data = _PageData(opts, rel_path, rel_path, relative_url_prefix, css_names,
                     True)
    data.update({
        'is_markdown': is_markdown,
        'has_outline': is_markdown or bool(code_outline),
        'code_outline': _CodeOutlineItems(code_outline),
        'rows': html_frag,
        'num_lines': summary['num_lines'],
        'num_sig_lines': summary['num_sig_lines'],
        'outline_slot': OUTLINE_SLOT,
        'rendered_slot': RENDERED_SLOT,
    })
    out_f.write(PAGE_T.expand(data, group=FILE_GROUP))


def WriteFilePages(in_f, out_dir, opts, attrs_f=sys.stdout):

    i = 0
    for rel_path, html_frag, summary in ReadFragments(in_f):
        html_size = len(html_frag)
        if html_size > 300000:
            out_path = os.path.join(out_dir, rel_path)
            try:
                os.makedirs(os.path.dirname(out_path))
            except OSError:
                pass

            shutil.copyfile(rel_path, out_path)

            # Attrs are parsed by MakeTree(), and then used by WriteDirsHtml().
            # So we can print the right link.
            print('%s raw=1' % rel_path, file=attrs_f)

            file_size = os.path.getsize(rel_path)
            log('Big HTML fragment of %.1f KB', float(html_size) / 1000)
            log('Copied %s -> %s, %.1f KB', rel_path, out_path,
                float(file_size) / 1000)

            continue

        html_out = os.path.join(out_dir, rel_path + '.html')

        try:
            os.makedirs(os.path.dirname(html_out))
        except OSError:
            pass

        with open(html_out, 'w') as out_f:
            _WriteFilePage(rel_path, html_frag, summary, opts, out_f)

        print('%s lines=%d' % (rel_path, summary['num_lines']), file=attrs_f)

        i += 1

    log('Wrote %d file pages', i)


class DirNode:
    """Entry in the file system tree.

    Similar to test/wild_report.py
    """

    def __init__(self):
        # type: () -> None
        self.files = {}  # filename -> attrs dict
        self.dirs = {}  # subdir name -> DirNode object

        # Can accumulate total lines here
        self.subtree_stats = {}  # name -> value


def DebugPrint(node, indent=0):
    """Pretty-print our tree data structure."""
    ind = indent * '    '
    #print('FILES', node.files.keys())
    for name in node.files:
        print('%s%s - %s' % (ind, name, node.files[name]))

    for name, child in node.dirs.iteritems():
        print('%s%s/ - %s' % (ind, name, child.subtree_stats))
        DebugPrint(child, indent=indent + 1)


def UpdateNodes(node, path_parts, attrs):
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
        # TODO: Update subtree_stats

    else:
        # leaf node
        node.files[first] = attrs


def MakeTree(stdin, root_node):
    """Reads a stream of lines Each line contains a path and key=value attrs.

    - Doesn't handle filenames with spaces
    - Doesn't handle empty dirs that are leaves (since only files are first
      class)
    """
    for line in sys.stdin:
        parts = line.split()
        path = parts[0]

        # Examples:
        # {'lines': '345'}
        # {'raw': '1'}
        attrs = {}
        for part in parts[1:]:
            k, v = part.split('=')
            attrs[k] = v

        path_parts = path.split('/')
        UpdateNodes(root_node, path_parts, attrs)


def FillFilePages(node, out_dir, rel_dir, root_node, opts):
    # type: (DirNode, str, str, DirNode, Any) -> None
    """Fill in the slots that _WriteFilePage() left in a dir's Markdown pages."""
    for name, attrs in node.files.iteritems():
        if not name.endswith('.md') or attrs.get('raw'):
            continue  # no slots, or copied and not a page

        page = os.path.join(out_dir, name + '.html')
        with open(page) as f:
            s = f.read()

        rendered, outline = src_tree_md.Render(
            os.path.join(rel_dir, name),
            root_node,
            convert_pipe_tables=opts.convert_pipe_tables,
            insert_toc=False)
        s = s.replace(OUTLINE_SLOT, _OutlineHtml(outline))
        s = s.replace(RENDERED_SLOT, rendered)

        with open(page, 'w') as f:
            f.write(s)


def ReadmeName(node):
    # type: (DirNode) -> Optional[str]
    """README.md, README.txt, or README, if the dir has one."""
    for name in ['README.md', 'README.txt', 'README']:
        attrs = node.files.get(name)
        if attrs is not None and not attrs.get('raw'):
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


def WriteDirsHtml(node,
                  out_dir,
                  opts,
                  root_node,
                  rel_path='',
                  relative_url_prefix=''):
    #log('WriteDirectory %s %s %s', out_dir, rel_path, relative_url_prefix)

    files = []
    for name in sorted(node.files):
        attrs = node.files[name]

        # Big files are raw, e.g. match.re2c.h and syntax_asdl.py
        url = name if attrs.get('raw') else '%s.html' % name
        f = {'url': url, 'anchor': name}
        files.append(f)

    dirs = []
    for name in sorted(node.dirs):
        dirs.append({'name': name})

    css_names = ['base.css', 'src-tree.css']
    if ReadmeName(node) is not None:
        css_names.append('src-tree-md.css')

    data = _PageData(opts, '%s - Listing' % rel_path, rel_path,
                     relative_url_prefix, css_names, False)
    data.update({
        'dirs': dirs,
        'files': files,
        'readme': ReadmeData(node, rel_path, root_node, opts),
    })

    path = os.path.join(out_dir, 'index.html')
    with open(path, 'w') as f:
        f.write(PAGE_T.expand(data, group=DIR_GROUP))

    FillFilePages(node, out_dir, rel_path, root_node, opts)

    # Recursive
    for name, child in node.dirs.iteritems():
        child_out = os.path.join(out_dir, name)
        child_rel = os.path.join(rel_path, name)
        child_prefix = relative_url_prefix + '../'
        WriteDirsHtml(child,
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

    elif action == 'write-file-pages':

        out_dir = argv[2]
        WriteFilePages(sys.stdin, out_dir, opts)

    elif action == 'dirs':
        # stdin: a bunch of merged ATTRs file?

        # We load them, and write a whole tree?
        out_dir = argv[2]

        # I think we make a big data structure here

        root_node = DirNode()
        MakeTree(sys.stdin, root_node)

        if 0:
            DebugPrint(root_node)

        WriteDirsHtml(root_node, out_dir, opts, root_node)

    else:
        raise RuntimeError('Invalid action %r' % action)


if __name__ == '__main__':
    main(sys.argv)
