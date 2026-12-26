Review Lessons: src-tree, December 2026
======================================

Lessons from reviewing [PR #2704](https://github.com/oils-for-unix/oils/pull/2704),
which added Markdown rendering, outlines, and pipe tables to
`doctools/src_tree.py`.  Most of the code was written by Claude.  Several of the
review comments found real bugs, and most of them came from the same mistake:
**shotgun parsing**.

## Shotgun Parsing

[Shotgun parsing](https://langsec.org/) mixes checks and rewrites of the input
into the code that processes it, instead of recognizing the whole input with a
grammar first.  In Oils, we:

- Recognize the input fully, then process the recognized structure.
- Use regular languages for lexing: an alternation of tokens, matched at a
  position, so every character belongs to a token.  Avoid imperative regex
  features like lookbehind and backreferences.
- Reuse the parsers we already have, instead of writing a regex.

These were the important hacks:

**1. Regexes over HTML.**  `href="([^"#:]+)"` was used to find links, and
`<h([2-4])>(.*?)</h\1>` plus `<[^>]+>` to find and strip headings.

- *Principle violated:* HTML isn't a regular language, and the regex doesn't
  know the context of what it matches.  It matched `data-href="..."` too, and
  `[^"#:]+` broke `plan.py?x=1#L3` into `plan.py?x=1.html#L3`.
- *Fix:* Lex with `data_lang/htm8.py`, and only change the `href` of `<a>`
  tags, like `oils_doc.ExpandLinks()`.  Find headings with
  `cmark.TocExtractor`.

**2. Ad hoc tests instead of a grammar.**  A URL was "relative" if
`not url.startswith('/') and ':' not in url`.

- *Principle violated:* URLs have a grammar (RFC 3986).  The ad hoc test
  treated `c/a:b.py` as absolute, since a `:` after the first `/` isn't a
  scheme.
- *Fix:* `util.IsRelativePath()`, which uses `urlparse.urlsplit()`.

**3. String surgery and lookbehind instead of a lexer.**  Pipe table cells were
split with `strip()`, `[1:]`, `endswith('|') and not endswith('\\|')`, and
`(?<!\\)\|`.

- *Principle violated:* `\|` is an escape, which is a lexing problem.
  Lookbehind is an imperative regex feature that hides the token structure.
- *Fix:* A token regex in `doctools/pipe_table_compat.py` where `\|`, `|`,
  and cell text are each tokens, used with `re.findall()`.  Every character
  is part of a token.

**4. Rewriting the input before the real parser runs.**
`md.replace('<div id="toc">', '<div>')` was used to stop `cmark.py` from
inserting a TOC.

- *Principle violated:* A text replacement doesn't know the context.  It also
  changed an example in a code block in `doc/doc-toolchain.md`, and missed
  `<div id="dense-toc">`, so `doc/ref` pages had two TOCs.
- *Fix:* Change the parser's behavior, not its input: `cmark.Render(...,
  insert_toc=False)`.

**5. Re-implementing a parser we already have.**  Heading anchors were made with
`re.sub(r'[^a-z0-9]+', '-', ...)`.

- *Principle violated:* Two implementations of the same rule disagree.
  `## OILS_VERSION` got `#oils-version` here, but `#oils_version` on
  oils.pub and Github, so in-page links broke.
- *Fix:* `html_lib.PrettyHref()`, which the doc TOCs already use.

## Readability

- **Regexes:** use `re.VERBOSE`, with a comment on each part, and `[ ]`
  for a literal space.
- **HTML:** generate it with JSON Template (`vendor/jsontemplate.py`), not
  `%`, `+`, or `''.join()`.  `{@}` is the cursor, and `{.template NAME}`
  with `{.define NAME}` lets one template include another.
- **Consolidated templates:** show the whole page layout at once.  In
  `src_tree.py`, `PAGE_T` is the shared layout, and `FILE_BODY_T` and
  `DIR_BODY_T` are the bodies.
- **Indent the HTML** in templates.  Whitespace only matters in `<pre>`,
  `<textarea>`, and inline content.
- **Multi-line strings:** use `M('''...''')` from `doctools/util.py`, not
  `'\n'` in strings.
- **Comments** say why, e.g. why `<aside>`, `<nav>`, and `<details>` are used.
- **Docstrings** give concrete examples of input and output.

## Other Rules

- **Data flow over patching.**  This is another way to avoid shotgun parsing.
  Compute the data first (line counts, the dir tree, outlines), then render
  once.  Don't render and then fix up the output, e.g. with placeholder slots
  and `s.replace()`, or by recovering a line number from an anchor like
  `'L12'[1:]`.  If you're about to call `replace()` on generated text, the
  data dependencies are in the wrong order.
- **Reuse the repo's infrastructure.**  Search the repo before writing new code.
  This review used:
  - `vendor/jsontemplate.py`, used in `test/wild_report.py`
  - `data_lang/htm8.py`, an HTML lexer
  - `cmark.TocExtractor` and `html_lib.PrettyHref()` for headings
  - `split_doc.ParseFrontMatter()`
  - `util.M()` for multi-line strings
  - `optparse` for flags, not hand-written option parsing
