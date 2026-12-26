#!/usr/bin/env python2
"""src_tree.py: Publish a directory tree as HTML.

TODO:

- dir listing:
  - should have columns
  - or add line counts, and file counts?

- Could use JSON Template {.template} like test/wild_report.py
  - for consistent header and all that

AUTO

- overview.html and for-translation.html should link to these files, not Github
"""
from __future__ import print_function

import cStringIO
import json
import optparse
import os
import re
import shutil
import sys
import urllib
import urlparse
try:
    import html
except ImportError:
    import cgi as html  # type: ignore

from vendor.typing import Any, Dict, IO, List, Optional, Set, Tuple

from doctools.util import log
from doctools import cmark
from doctools import pipe_table_compat
from doctools import split_doc
from doctools import html_head
from test import wild_report
from vendor import jsontemplate

T = jsontemplate.Template


def DetectType(path):

    # Most support moved to src-tree.sh and micro-syntax

    if path.endswith('.test.sh'):
        return 'spec'

    else:
        return 'other'


def ParseSiteOpts(argv):
    # type: (List[str]) -> Any
    """How the tree links to things outside it.

    The defaults are for the Oils release, where the tree is
    release/$VERSION/pub/src-tree.wwz, and CSS is in release/$VERSION/web.
    """
    p = optparse.OptionParser()
    p.add_option('--web-prefix',
                 default='../../web',
                 help='Dir with base.css and src-tree.css, relative to the '
                 'root of the tree')
    p.add_option('--root-name',
                 default='OILS',
                 help='Name of the root dir in breadcrumbs')
    p.add_option('--pipe-table-compat',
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

    opts, args = p.parse_args(argv)
    if args:
        raise RuntimeError('Unexpected args %s' % args)
    return opts


def IsRelativePath(url):
    # type: (str) -> bool
    """A relative-path reference in RFC 3986 section 4.2, like .. or a/b.html

    Not https://x, mailto:x, //host/x, /x, or #frag.
    """
    scheme, netloc, path, _, _ = urlparse.urlsplit(url)
    return (not scheme and not netloc and path != '' and
            not path.startswith('/'))


TOP_BAR_LINKS_T = T("""\
{.section links}
<span id="home-link">
{.repeated section @}
  <a href="{url|html-attr-value}">{anchor}</a>
{.alternates with}
  |
{.end}
</span>
{.end}
""",
                    default_formatter='html')


def TopBarLinks(opts, relative_url_prefix, rel_path=None):
    # type: (Any, str, Optional[str]) -> str
    """Links to the source of a file, and the --nav-url.

    Args:
      relative_url_prefix: relative URL of the root of the tree, like ../../
    """
    links = []  # type: List[Dict[str, str]]
    if rel_path is not None and opts.git_url:
        links.append({'url': opts.git_url % rel_path, 'anchor': opts.git_anchor})
    if opts.nav_url:
        nav_url = opts.nav_url
        # Like --web-prefix, a relative path is relative to the root of the
        # tree.  Each page is at a different depth, so it needs a prefix.
        if IsRelativePath(nav_url):
            nav_url = relative_url_prefix + nav_url
        links.append({'url': nav_url, 'anchor': opts.nav_anchor})
    return TOP_BAR_LINKS_T.expand({'links': links})


def Breadcrumb(rel_path, out_f, opts, is_file=False):
    offset = -1 if is_file else 0
    data = wild_report.MakeNav(rel_path,
                               root_name=opts.root_name,
                               offset=offset)
    out_f.write(wild_report.NAV_TEMPLATE.expand({'nav': data}))


# CSS class .line has white-space: pre

# To avoid copy-paste problem, you could try the <div> solutions like this:
# https://gitlab.com/gitlab-examples/python-getting-started/-/blob/master/manage.py?ref_type=heads

# Note: we are compressing some stuff

ROW_T = T("""\
<tr>
  <td class=num>{line_num}</td>
  <td id=L{line_num}>
    <span class="line {.section line_class}{@}{.end}">{line}</span>
  </td>
</tr>
""",
          default_formatter='html')

LISTING_T = T("""\
{.section dirs}
<h1>Dirs</h1>
<div id="dirs" class="listing">
  {.repeated section @}
    <a href="{name|htmltag}/index.html">{name|html}/</a> <br/>
  {.end}
</div>
{.end}

{.section files}
<h1>Files</h1>
<div id="files" class="listing">
  {.repeated section @}
    <a href="{url|htmltag}">{anchor|html}</a> <br/>
  {.end}
</div>
{.end}
""")

FILE_COUNTS_T = T("""\
<div id="file-counts"> {num_lines} lines, {num_sig_lines} significant </div>
""",
                  default_formatter='html')


def SpecFiles(pairs, attrs_f):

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

                out_f.write(ROW_T.expand(row))

                line_num += 1

            # could be parsed by 'dirs'
            print('%s lines=%d' % (path, line_num), file=attrs_f)

            out_f.write('''
        </table>
      </body>
    </html>''')

    return i + 1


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


# A file page has the same top bar as a dir page, then the code or doc, with a
# Outline sidebar.  For Markdown, WriteFilePage() leaves these slots for
# WriteDirsHtml() to fill in, because rendering links needs the whole tree.
OUTLINE_SLOT = '<!-- src-tree: outline -->'
RENDERED_SLOT = '<!-- src-tree: rendered -->'

# On narrow screens, the Outline is a <details> under the top bar instead of a
# sidebar.  The CSS shows one or the other.
#
# - <details> is collapsible without JavaScript, and starts collapsed, so the
#   Outline doesn't push the content down on a phone.
# - <nav> marks a block of navigation links, and <aside> marks content beside
#   the main content.  They don't change the layout (we style them by class),
#   but they're "landmarks" for screen readers, and reader modes can skip them.
#
# For Markdown, <span id="source"> is the :target that shows the source.
FILE_PAGE_T = T("""\
<body>
  {.section is_markdown}
  <span id="source"></span>
  {.end}
  <div class="topbar">
    {crumbs|raw}
    {links|raw}
  </div>
  {.section outline}
  <details class="mobile-outline">
    <summary>Outline</summary>
    <nav class="sidelist">
      {@|raw}
    </nav>
  </details>
  {.end}
  <div class="page">
    <main>
      {main|raw}
    </main>
    {.section outline}
    <aside class="side right">
      <div class="side-inner">
        <div class="side-title">Outline</div>
        <nav class="sidelist">
          {@|raw}
        </nav>
      </div>
    </aside>
    {.end}
  </div>
</body>
</html>
""",
                default_formatter='html')

CODE_T = T("""\
<div class="code">
  <table>
    {rows|raw}
  </table>
</div>
""",
           default_formatter='html')

# Markdown is rendered by default; #source, or a line like #L12, shows the
# source.  See web/src-tree.css.
MARKDOWN_MAIN_T = T("""\
<div class="view-switch">
  <a class="view-rendered" href="#">Rendered</a> |
  <a class="view-source" href="#source">Source</a>
</div>
<div id="rendered" class="rendered-md">
  {rendered|raw}
</div>
<div id="source-view">
  {code|raw}
</div>
""",
                    default_formatter='html')

# A class or def.  CodeOutline() uses the indent to show only top-level defs
# and methods, not nested functions.
PY_DEF_RE = re.compile(
    r'''
    ^ ( [ ]* )            # indent, 4 spaces per level
    ( class | def ) [ ]
    ( \w+ )               # name
    ''', re.VERBOSE)

# A shell function like f() or my-func(), at the start of a line.  Indented
# ones are nested functions, or text in a here doc, so we skip them.
# 'function f {' isn't detected.
SH_FUNC_RE = re.compile(
    r'''
    ^ ( [A-Za-z_] [\w-]* )  # name, which may have - in shell
    \(\)
    ''', re.VERBOSE)
SHELL_EXTS = ('.sh', '.bash', '.osh', '.ysh')


def CodeOutline(path, lines):
    # type: (str, List[str]) -> List[Tuple[int, str, str]]
    """Python classes, functions and methods, or shell functions.

    Returns a list of (indent, label HTML, anchor).
    """
    outline = []  # type: List[Tuple[int, str, str]]
    in_class = False
    for i, line in enumerate(lines, 1):
        if path.endswith('.py'):
            m = PY_DEF_RE.match(line)
            if not m:
                continue
            indent = len(m.group(1)) // 4
            if indent == 0:
                in_class = m.group(2) == 'class'
            elif indent > 1 or not in_class:
                continue  # only top-level defs, and methods
            label = m.group(3) if m.group(2) == 'class' else m.group(3) + '()'
            outline.append((indent, label, 'L%d' % i))

        elif path.endswith(SHELL_EXTS):
            m = SH_FUNC_RE.match(line)
            if m:
                outline.append((0, m.group(1), 'L%d' % i))
    return outline


# The label is HTML, e.g. a Markdown heading with &amp;
OUTLINE_T = T("""\
{.repeated section items}
<a class="ind{indent}" href="#{anchor|html-attr-value}">{label|raw}</a>
{.end}
""",
              default_formatter='html')

# A table of (line number, link), for code
CODE_OUTLINE_T = T("""\
<table class="outline">
  {.repeated section items}
  <tr>
    <td class="num">{line_num}</td>
    <td><a class="ind{indent}" href="#{anchor|html-attr-value}">{label|raw}</a></td>
  </tr>
  {.end}
</table>
""",
                   default_formatter='html')


def _OutlineItems(outline):
    # type: (List[Tuple[int, str, str]]) -> List[Dict[str, Any]]
    return [{
        'indent': indent,
        'label': label,
        'anchor': anchor,
        'line_num': anchor[1:],  # L12 -> 12, for code
    } for indent, label, anchor in outline]


def OutlineHtml(outline):
    # type: (List[Tuple[int, str, str]]) -> str
    return OUTLINE_T.expand({'items': _OutlineItems(outline)})


def CodeOutlineHtml(outline):
    # type: (List[Tuple[int, str, str]]) -> str
    return CODE_OUTLINE_T.expand({'items': _OutlineItems(outline)})


def WriteFilePage(rel_path, html_frag, summary, opts, out_f):
    # type: (str, str, Dict[str, Any], Any, IO[str]) -> None
    relative_url_prefix = '../' * rel_path.count('/')  # How deep are we?
    css_urls = ['%s%s/src-tree.css' % (relative_url_prefix, opts.web_prefix)]
    if rel_path.endswith('.md'):
        css_urls.append('%s%s/src-tree-md.css' %
                        (relative_url_prefix, opts.web_prefix))
    html_head.Write(out_f, rel_path, css_urls=css_urls)

    crumbs = cStringIO.StringIO()
    Breadcrumb(rel_path, crumbs, opts, is_file=True)

    counts = FILE_COUNTS_T.expand(summary)
    code = CODE_T.expand({'rows': html_frag})

    is_markdown = rel_path.endswith('.md')
    if is_markdown:
        # Like code, the line counts go below the outline.  CSS shows them
        # with the source.
        outline = OUTLINE_SLOT + counts
        main = MARKDOWN_MAIN_T.expand({'rendered': RENDERED_SLOT, 'code': code})
    else:
        with open(rel_path) as f:
            code_outline = CodeOutline(rel_path, f.readlines())
        if code_outline:
            # The line counts go below the outline
            outline = CodeOutlineHtml(code_outline) + counts
            main = code
        else:
            outline = ''
            main = counts + code

    out_f.write(
        FILE_PAGE_T.expand({
            'is_markdown': is_markdown,
            'crumbs': crumbs.getvalue(),
            'links': TopBarLinks(opts, relative_url_prefix, rel_path=rel_path),
            'outline': outline,
            'main': main,
        }))


def WriteHtmlFragments(in_f, out_dir, opts, attrs_f=sys.stdout):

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
            WriteFilePage(rel_path, html_frag, summary, opts, out_f)

        print('%s lines=%d' % (rel_path, summary['num_lines']),
              file=attrs_f)

        i += 1

    log('Wrote %d HTML fragments', i)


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


def _Lookup(root_node, path):
    # type: (DirNode, str) -> Tuple[Optional[DirNode], Optional[Dict[str, str]]]
    """Find a path in the tree.

    Returns (dir node, None) for a dir, (None, attrs) for a file, or (None,
    None) if it's not in the tree.
    """
    if path == '.':
        return root_node, None

    parts = path.split('/')
    node = root_node
    for part in parts[:-1]:
        node = node.dirs.get(part)
        if node is None:
            return None, None

    last = parts[-1]
    if last in node.dirs:
        return node.dirs[last], None
    return None, node.files.get(last)


# An href attribute.  FixLinks() parses the URL with urlparse.
HREF_RE = re.compile(
    r'''
    href="
    ( [^"]* )   # the URL, which is HTML-escaped
    "
    ''', re.VERBOSE)


def FixLinks(html_str, rel_dir, root_node):
    # type: (str, str, DirNode) -> str
    """Point the relative links of a README at pages in the tree.

    plan.py -> plan.py.html, and doc/ -> doc/index.html
    """

    def Repl(m):
        href = m.group(1)
        if not IsRelativePath(href):
            return m.group(0)  # https://, mailto:, /x, or #frag

        scheme, netloc, path, query, frag = urlparse.urlsplit(href)

        # a%20b.md is the file 'a b.md'.  A path with & is HTML-escaped as
        # &amp; here, so it won't be found; that's OK.
        tree_path = os.path.normpath(
            os.path.join(rel_dir, urllib.unquote(path)))
        dir_node, attrs = _Lookup(root_node, tree_path)
        if dir_node is not None:
            path = path.rstrip('/') + '/index.html'
        elif attrs is not None and not attrs.get('raw'):
            path += '.html'
        else:
            return m.group(0)  # a raw file, or not in the tree

        # Keep the ?query and #frag
        return 'href="%s"' % urlparse.urlunsplit(
            (scheme, netloc, path, query, frag))

    return HREF_RE.sub(Repl, html_str)


H_RE = re.compile(r'<h([2-4])>(.*?)</h\1>', re.S)
TAG_RE = re.compile(r'<[^>]+>')


def AddHeadingIds(html_str):
    # type: (str) -> Tuple[str, List[Tuple[int, str, str]]]
    """Give h2 to h4 an id, and return the outline that links to them."""
    outline = []  # type: List[Tuple[int, str, str]]
    seen = set()  # type: Set[str]

    def Repl(m):
        level = int(m.group(1))
        inner = m.group(2)

        label = TAG_RE.sub('', inner)  # still HTML, e.g. &amp;
        anchor = re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')
        unique = anchor
        i = 2
        while unique in seen:
            unique = '%s-%d' % (anchor, i)
            i += 1
        seen.add(unique)

        outline.append((level - 2, label, unique))
        return '<h%d id="%s">%s</h%d>' % (level, unique, inner, level)

    return H_RE.sub(Repl, html_str), outline


# Like Github: a table with the names as the header, and one row
FRONT_MATTER_T = T("""\
{.section pairs}
<table class="front-matter">
  <thead>
    <tr>
      {.repeated section @}
      <th>{name}</th>
      {.end}
    </tr>
  </thead>
  <tr>
    {.repeated section @}
    <td>{value}</td>
    {.end}
  </tr>
</table>
{.end}
""",
                   default_formatter='html')


def FrontMatterTable(pairs):
    # type: (List[Tuple[str, str]]) -> str
    return FRONT_MATTER_T.expand(
        {'pairs': [{'name': name, 'value': value} for name, value in pairs]})


def RenderMarkdown(path, root_node, pipe_tables, toc=True):
    # type: (str, DirNode, bool, bool) -> Tuple[str, List[Tuple[int, str, str]]]
    """Markdown -> HTML, with links pointing into the tree, and its outline.

    Args:
      pipe_tables: convert | a | b | tables, which cmark doesn't support
      toc: False to drop <div id="toc">, for pages with an outline sidebar
    """
    with open(path) as f:
        md = f.read()
    if not toc:
        md = md.replace('<div id="toc">', '<div>')
    if pipe_tables:
        md = pipe_table_compat.ToUlTable(md)

    front_matter = []  # type: List[Tuple[str, str]]
    f = cStringIO.StringIO(md)
    if f.readline().strip() == '---':
        try:
            front_matter = split_doc.ParseFrontMatter(f)
            md = f.read()
        except RuntimeError:
            pass  # not front matter, e.g. a horizontal rule

    cmark_opts, _ = cmark.Options().parse_args([])
    html_f = cStringIO.StringIO()
    try:
        cmark.Render(cmark_opts, {}, cStringIO.StringIO(md), html_f)
    except Exception as e:  # e.g. htm8.ParseError from a ul-table
        log('Error rendering %s: %s', path, e)
        return '<p>(Error rendering Markdown: %s)</p>' % html.escape(
            str(e)), []

    h, outline = AddHeadingIds(
        FixLinks(html_f.getvalue(), os.path.dirname(path), root_node))
    return FrontMatterTable(front_matter) + h, outline


def FillFilePages(node, out_dir, rel_dir, root_node, opts):
    # type: (DirNode, str, str, DirNode, Any) -> None
    """Fill in the slots that WriteFilePage() left in a dir's Markdown pages."""
    for name, attrs in node.files.iteritems():
        if not name.endswith('.md') or attrs.get('raw'):
            continue  # no slots, or copied and not a page

        page = os.path.join(out_dir, name + '.html')
        with open(page) as f:
            s = f.read()

        rendered, outline = RenderMarkdown(os.path.join(rel_dir, name),
                                           root_node,
                                           opts.pipe_table_compat,
                                           toc=False)
        s = s.replace(OUTLINE_SLOT, OutlineHtml(outline))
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


# Either rendered Markdown, or plain text
README_T = T("""\
<div id="readme" class="rendered-md">
  <div id="readme-name">{name}</div>
  {.section rendered}
  {@|raw}
  {.end}
  {.section text}
  <pre>{@}</pre>
  {.end}
</div>
""",
             default_formatter='html')


def ReadmeHtml(node, rel_dir, root_node, opts):
    # type: (DirNode, str, DirNode, Any) -> str
    """Render a dir's README.md, README.txt, or README below the listing."""
    name = ReadmeName(node)
    if name is None:
        return ''

    path = os.path.join(rel_dir, name)
    data = {'name': name, 'rendered': None, 'text': None}
    if name.endswith('.md'):
        data['rendered'], _ = RenderMarkdown(path, root_node,
                                             opts.pipe_table_compat)
    else:
        with open(path) as f:
            data['text'] = f.read()
    return README_T.expand(data)


# Same top bar as file pages
DIR_PAGE_T = T("""\
<body>
  <div class="topbar">
    {crumbs|raw}
    {links|raw}
  </div>
  {listing|raw}
  {readme|raw}
</body>
</html>
""",
               default_formatter='html')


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

    data = {'files': files, 'dirs': dirs}
    body = LISTING_T.expand(data)

    path = os.path.join(out_dir, 'index.html')
    with open(path, 'w') as f:

        title = '%s - Listing' % rel_path
        prefix = relative_url_prefix + opts.web_prefix
        css_urls = ['%s/base.css' % prefix, '%s/src-tree.css' % prefix]
        if ReadmeName(node) is not None:
            css_urls.append('%s/src-tree-md.css' % prefix)
        html_head.Write(f, title, css_urls=css_urls)

        crumbs = cStringIO.StringIO()
        Breadcrumb(rel_path, crumbs, opts)

        f.write(
            DIR_PAGE_T.expand({
                'crumbs': crumbs.getvalue(),
                'links': TopBarLinks(opts, relative_url_prefix),
                'listing': body,
                'readme': ReadmeHtml(node, rel_path, root_node, opts),
            }))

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


def main(argv):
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

    elif action == 'write-html-fragments':

        out_dir = argv[2]
        opts = ParseSiteOpts(argv[3:])
        WriteHtmlFragments(sys.stdin, out_dir, opts)

    elif action == 'dirs':
        # stdin: a bunch of merged ATTRs file?

        # We load them, and write a whole tree?
        out_dir = argv[2]
        opts = ParseSiteOpts(argv[3:])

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
