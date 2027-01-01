"""
templates.py
"""
from __future__ import print_function

from typing import Any

from test import wild_report
from vendor import jsontemplate

T = jsontemplate.Template  # type: Any
MakeTemplateGroup = jsontemplate.MakeTemplateGroup  # type: Any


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


