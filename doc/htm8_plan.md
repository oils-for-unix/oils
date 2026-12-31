---
in_progress: yes
default_highlighter: oils-sh
---

HTM8 Plan - A Strict Subset of HTML5
====================================

(Note: drafted by Claude!)

This is a design for the full HTM8 language.  See [htm8.md](htm8.html) for the
goals.

<div id="toc">
</div>

## The Definition and the Guarantee

A byte string is **valid HTM8** if:

1. It **lexes** under the HTM8 lexical rules (layers 1 to 3 below), and
1. It **matches the tree grammar** (layer 4), which replaces
   `htm8_util.Validate()`.

The guarantee: for every valid HTM8 document, the HTML5 parser

- reports **zero parse errors**, and
- builds a DOM whose nesting is **exactly** the nesting of the HTM8 tags.  There
  are no implied tags, no auto-closing, and no reparenting.

So any HTM8 tool reads a document the same way a browser does, by construction.
"Emitting HTM8 as HTML5 just works" because of this guarantee.

Lexing alone can't give this guarantee.  Most of the places where HTML5 builds
a different tree come from the HTML5 tree builder, not the tokenizer.

Note: HTML5 does define parse errors, like `duplicate-attribute` and
`missing-attribute-value`.  It also defines how to recover from each one, so
browsers never stop.  HTM8 rejects instead of recovering.

## Layer 1: Input

- Valid **UTF-8** only.
- No BOM.
- **NUL** is a syntax error, like HTML5's `unexpected-null-character`.  It must
  never silently end the document.
- No C0 control characters other than tab, LF, and FF.  No Unicode
  noncharacters.  (Both are HTML5 parse errors.)
- No CR.  HTML5 normalizes CRLF and CR to LF before tokenizing, so the DOM text
  would differ from the bytes.

## Layer 2: Tokens

### Text

Any characters except `<` and `&`.  A raw `>` is OK, like HTML5.

### Character References

- **Numeric**: `&#955;` and `&#x3bc;`.  The `;` is required.  The code point
  must not be 0, a surrogate, a noncharacter, a control character, or greater
  than U+10FFFF.  (HTML5 has a named parse error for each.)
- **Named**: `&amp;` etc.  The `;` is required, and the name must be on a
  **short list**:

```none
amp lt gt quot apos nbsp
```

  HTML5 has 2231 names.  We don't want to remember them.

### The Bare Ampersand

HTML5 treats a bare `&` as text, **unless** it happens to spell one of about
100 "legacy" entity names, which are decoded even without a `;`:

<table>

- thead
  - Input
  - HTML5
- tr
  - `AT&T` in text
  - `AT&T`
- tr
  - `a&nothing` in text
  - `a¬hing`, with a parse error
- tr
  - `x &copy=2` in text
  - `x ©=2`, with a parse error
- tr
  - `href="?a=1&copy=2"`
  - `?a=1&copy=2` (not decoded)
- tr
  - `href="?a&copy"`
  - `?a©` (decoded)

</table>

In attribute values, a legacy name followed by `=` or an alphanumeric char is
not decoded.  That's why query strings work.

HTM8 rules, which don't require knowing the legacy names:

- **In text**: `&` must be followed by whitespace or punctuation, or start a
  complete character reference.  (So `AT&T` is an error, even though HTML5
  reads it correctly.)
- **In attribute values**: the same, plus `&name=` is allowed, for query
  strings.

### Comments

`<!-- ... -->`, where the body:

- doesn't start with `>` or `->` (HTML5 `abrupt-closing-of-empty-comment`)
- doesn't contain `<!--`, `-->`, or `--!>`
- doesn't end with `<!-`

A simpler alternative is the XML rule: no `--` anywhere in the body.

### Doctype

Exactly `<!DOCTYPE html>`, case-insensitive, and only at the start of a
document.

Any other doctype, or none, puts the browser in **quirks mode**, which changes
parsing, not just CSS.  For example, `<table>` doesn't close an open `<p>`.

### Start Tags and End Tags

- `<name attrs>` and `</name>`.
- Names are **case-insensitive**, like HTML5.  They're compared in canonical
  lower case.
- The name must be a known HTML5 element (about 110), or a custom element (a
  name containing `-`).  The tree grammar needs to know each element's
  category.
- End tags have no attributes (HTML5 `end-tag-with-attributes`).
- `/>` is allowed **only** on void elements.  On any other element, HTML5
  ignores the `/` and leaves the element open
  (`non-void-html-element-start-tag-with-trailing-solidus`).

### Void Elements

These 13 elements have no end tag:

```none
area base br col embed hr img input link meta source track wbr
```

`<br>` and `<br/>` are both OK.  `</br>` is an error.

Note: `htm8_util.VOID_ELEMENTS` also has `param`.  I believe the WHATWG
list dropped it, along with the obsolete `<param>` element.

### Attributes

- Names are case-insensitive.
- **No duplicates**, compared case-insensitively (HTML5 `duplicate-attribute`).
- Whitespace is required between attributes
  (`missing-whitespace-between-attributes`).
- Whitespace around `=` is allowed, like HTML5.

Value syntaxes:

<table>

- thead
  - Syntax
  - Example
  - HTM8
- tr
  - Missing
  - `<input disabled>`
  - OK
- tr
  - Empty
  - `<a x=>`
  - **Error**: HTML5 `missing-attribute-value`
- tr
  - Unquoted
  - `<a href=foo>`
  - OK, with restrictions below
- tr
  - Double quoted
  - `<a href="foo">`
  - OK
- tr
  - Single quoted
  - `<a href='foo'>`
  - OK

</table>

Notes:

- `<a x= >` is also an Empty value, so it's an error.
- Unquoted values can't contain whitespace, quotes, `<`, `=`, or a backtick.
  They must not end with `/` right before `>`.  `<img src=/>` is ambiguous to humans, so it's
  an error.  (This is `no_ambiguous_slash`, which becomes the only mode.)
- `>` and `<` are allowed in quoted values, like HTML5.

### Raw Text: `<script>` and `<style>`

The content runs until the matching end tag, found **case-insensitively**.  So
`<script></SCRIPT>` is OK.

The content must not contain:

- `</script` or `</style`
- `<!--` (in `<script>`).  This avoids HTML5's "script data escaped"
  states, where `<!--<script>` changes where the script ends.

### Not in HTM8

These are lex errors:

- `<![CDATA[ ... ]]>`.  HTML5 only allows it inside `<svg>` and `<math>`.
- Processing instructions like `<?xml ... ?>`
- DTD declarations like `<!ELEMENT>`

## Layer 3: Elements Whose Content HTML5 Lexes Differently

The **lexer** doesn't need special modes for these.  The tree grammar handles
them.

- `<title>` and `<textarea>` are RCDATA in HTML5: text and character
  references, but no tags.  Their content model is text only.  So
  `<title>a <b>x</b></title>` is a tree grammar error, and HTM8 and HTML5
  never disagree.
- `<iframe>` is RAWTEXT in HTML5.  Its content model is empty:
  `<iframe src=...></iframe>`.
- `<pre>`, `<textarea>`, and `<listing>`: HTML5 drops a newline right after
  the start tag.  HTM8 forbids it.  (cmark emits `<pre><code>`, so this
  costs nothing.)

## Layer 4: The Tree Grammar

This layer replaces `htm8_util.Validate()`.  It checks tag balance, and more.

### Data

The language is defined by 4 tables.

(1) **Content models**.  A content model says what an element may directly
contain.  Most elements use one of two models:

- **Phrasing** is inline content: text, plus inline elements like
  `<a> <b> <code> <em> <span> <img> <br>`.  For example, `<p>` and `<h1>` contain only phrasing content.
- **Flow** is block content: phrasing, plus block elements like
  `<div> <p> <ul> <pre> <table> <blockquote>`.  For example, `<div>`, `<li>`, and `<td>` contain flow
  content.

About 30 elements have their own structure.  Each one has a rule, which is a
**regular expression over child element names**:

```none
html     : head body
head     : (title | meta | link | style | script | base)*
body     : Flow*
p        : Phrasing*
h1..h6   : Phrasing*
pre      : Phrasing*
ul, ol   : li*
li       : Flow*
dl       : (dt+ dd+)*
table    : caption? colgroup* thead? tbody+ tfoot?
colgroup : col*
thead, tbody, tfoot : tr*
tr       : (td | th)*
td, th   : Flow*
select   : (option | optgroup)*
title, textarea : #text
script, style   : #raw
iframe   : (empty)
```

(2) **Ancestor exclusions**.  Some rules are about **any** ancestor, not just
the parent:

- no `<a>` inside `<a>`, at any depth
- no `<form>` inside `<form>`
- no `<button>` inside `<button>`
- no interactive content (`<a> <button> <input>` etc.) inside `<a>` or
  `<button>`
- no `<label>` inside `<label>`

These can't be expressed as rules over children.  The checker keeps an
integer of bit flags, like `IN_A` and `IN_FORM`.  There are about 8.

(3) **Raw text elements**: `<script>` and `<style>`.  This is the only
per-element rule in the lexer.  It's listed here so that all per-element rules
are in one place.

(4) **Forbidden elements**:

<table>

- thead
  - Element
  - Why
- tr
  - `<xmp>` `<plaintext>` `<noembed>` `<noframes>`
  - Obsolete, with raw text content.  `<plaintext>` never ends.
- tr
  - `<noscript>`
  - Parses differently depending on whether JavaScript is enabled.
- tr
  - `<svg>` `<math>`
  - Foreign content, with different rules.  Out of scope for v1.

</table>

### Where HTML5 Conformance Isn't Enough

The content models are like HTML5's, but tightened in the places where the
HTML5 parser inserts or moves elements.

1. **Inserted elements**.  The parser inserts these, so HTM8 requires them:
   - `<html>`, `<head>`, and `<body>` in documents
   - `<tbody>` around `<tr>`.  A `<tr>` directly in `<table>` is
     conforming HTML5, but the parser inserts `<tbody>` anyway.
   - `<colgroup>` around `<col>`, and `<tr>` around `<td>`
1. **Implied end tags**.  Some start tags close an open element:
   - A block element inside `<p>` closes the `<p>`, and the later `</p>`
     creates a new empty `<p>`.  So `<p><div>x</div></p>` is balanced, but
     builds a different tree.
   - `<li>` in `<li>`, `<dt>` and `<dd>`, `<option>`, `<h2>` in
     `<h1>`, `<a>` in `<a>`, ruby's `<rt>` and `<rp>`.

   The rules in tables (1) and (2) forbid all of these.
1. **Foster parenting**.  Non-whitespace text directly inside `<table>`,
   `<tbody>`, or `<tr>` is moved before the table.  Only whitespace is
   allowed there.
1. **Misnested formatting**, like `<b><i></b></i>`, triggers the "adoption
   agency" algorithm.  The stack already rejects it as unbalanced.
1. **Other cases**: a nested `<form>` is ignored, and `<image>` is renamed
   to `<img>`.
1. **Whitespace after `</body>`** is moved into the body.  So the common
   `</body>\n</html>` leaves a newline in `<body>`.  We allow it, as a
   documented exception.

Optional end tags like `</li>` and `</p>` are **required** in HTM8, even
though HTML5 allows omitting them.

### Start Symbols

- `Document` is `<!DOCTYPE html>` followed by `<html>`.
- `BodyFragment` is `Flow*`.  This is what cmark emits, and what most of our
  doc processing sees.

### The Checker

It's a pull-based stack machine:

- On a start tag `<x>`:
  1. Is `x` a known element, and not forbidden?
  1. Step the parent's content model with `x`.
  1. Check the ancestor flags.
  1. Push `x`, start its content model, and set its flags.
- On an end tag `</x>`, check that `x` is the open element, and that its
  content model is in an accepting state.  (So a `<table>` must have a
  `<tbody>`.)  Then pop it, and restore the flags.

Each content model is a small DFA, so the checker doesn't allocate, and the
rules could be generated as re2c or tables.

Errors read like:

    <div> isn't allowed in <p>, which allows phrasing content

The stack also gives us element ranges, which are the basis of the APIs below.

## Out of Scope: Semantic Conformance

An optional **linter** layer could check:

- unique `id=` values
- required attributes, like `alt=` on `<img>`
- which attributes are allowed on which elements
- valid URLs
- one `<title>` per document

One exception belongs in the document rule: `<meta charset="utf-8">` must be
in the first 1024 bytes.  Without it (or an HTTP header), browsers may guess the
encoding, so "HTM8 is always UTF-8" isn't true from the browser's side.

## Testing Against html5lib

"Strict subset" can't be verified by reading rules.  We use `html5lib`, which
reports parse errors with their spec names, as an oracle.  For every valid HTM8
document:

1. `html5lib` reports **zero parse errors**.
1. The `html5lib` DOM, serialized, equals the HTM8 tree, serialized.

Inputs:

- the `VALID_*` unit test cases
- the corpus: `_release/VERSION/doc`, the oils.pub and oilshell.org goldens,
  and `oilshell.org__deploy`
- documents generated from the tree grammar, as a fuzzer

This also covers the TODO about the "fixed point" of browser serialization.

## APIs on Top

- `htm8.Lexer`: tokens with byte offsets.  Attributes are lexed eagerly.
- The tree checker: the same token stream, plus the open element stack.
- Element ranges: outer and inner start and end positions of an element.
- `htm8.Output`: lossless rewriting, by copying unchanged bytes.
- Streaming CSS selectors.  Tag, `id=`, `class=`, and attribute selectors,
  plus the child and descendant combinators, only need the stack.  Sibling
  combinators and `:nth-child()` need a counter per level.  `:has()` isn't
  streamable.
- A DOM tree, for callers that want one.

## Notes on Algorithms

These are goals from [htm8.md](htm8.html).  They all build on the subset
guarantee.

### Contextual Auto-Escaping

Like Go's `html/template`, the escaper needs to know the **context** of each
template hole:

- text
- a quoted or unquoted attribute value
- a URL attribute, like `href=` and `src=`
- an event handler attribute, like `onclick=`
- `<script>`, `<style>`, or a comment

Go's package tracks this with its own approximation of the HTML tokenizer.  If
the static parts of an HTM8 template are valid HTM8, then the context that HTM8
computes is the context the browser uses.  This is what "without parser
differentials" means.

Notes:

- Holes inside `<script>` and `<style>` need a JavaScript or CSS lexer to
  escape correctly.  Go does this.  The simplest version of HTM8 forbids holes
  there.
- Unquoted attribute values are the riskiest place for a hole.  Go adds quotes;
  HTM8 can just require quotes around holes.

### Filtering Untrusted HTML

Like what GitHub and Stack Overflow do with user content.

Most "mutation XSS" attacks on sanitizers come from parser differentials and
re-serialization.  The sanitizer reads the HTML one way, the browser re-parses
it another way, and some markup "escapes".  The usual tools are:

- namespace confusion with `<svg>` and `<math>`
- `<style>` inside `<svg>`
- `<noscript>`
- comments
- implied tags

HTM8 forbids almost all of these, in the lexer or in the tree grammar.  So the
filter is:

1. valid HTM8
1. an allowlist of elements and attributes
1. URL checks on `href=` and `src=`, e.g. no `javascript:`
1. no event handler attributes like `onclick=`, and no `style=`

This fits the pull style.  The filter either rejects the input, or strips it
with `htm8.Output`, without allocating a tree.  The allowlist could go in the
linter layer.

### Streaming CSS Selectors

The tree checker's stack gives us the ancestors of the current element, so
these selectors can be matched while streaming:

- tag, `#id`, `.class`, and `[attr]` selectors
- the descendant and child combinators

These need a little state per level, like a counter or the previous sibling's
name, but are still streaming and zero-alloc:

- the sibling combinators `+` and `~`
- `:nth-child()`

`:has()` isn't streamable, because it looks ahead into descendants.  It needs a
DOM tree, or a buffered element range.

The stack also gives **element ranges**: the outer and inner start and end
positions of an element.  That's the first API to build on the checker.

## Known Bugs

1. **`/>` on non-void elements**.  The lexer returns `StartEndTag` for any
   tag, and `Validate()` accepts `<div/>`.  HTML5 leaves the `<div>` open.
1. **NUL silently truncates**.  `'a\x00b'` lexes as `RawData 'a'`, then
   `EndOfStream`.  It should be a syntax error.
1. **`ToText(s, left, right)` overruns `right`**.  The lexer's regexes ignore
   `right_pos`, so a `RawData` token can extend past it, and an assertion
   fails.  Example: `ToText(s, *lx.AttrValueSpan('href'))` on
   `<a href="?a=1&amp;b=2">`.
1. **`ToText()` raises `KeyError`** on named entities other than the 5 XML
   names, like `&nbsp;`.  The lexer accepts any `&name;`.
1. **`<script>...</SCRIPT>` is an error**.  The end tag search is
   case-sensitive, which is inconsistent with case-insensitive names.
1. **HTM8 and HTML5 read some valid input differently**:
   - The content of `<title>`, `<textarea>`, `<xmp>`, `<iframe>`,
     `<noembed>`, and `<noframes>` is lexed as markup.  HTML5 lexes it as
     text.
   - Legacy entities without `;`: `x &copy=2` in text.
1. **These HTML5 parse errors are accepted**: duplicate attributes, and the
   Empty value `<a x=>`.
1. **`FindPreBlocks()` misses an `Invalid` check** on the token after
   `</code>`.  This is a symptom of the `EndOfStream` / `Invalid` idiom
   being copied to every loop.
1. **Balanced tags don't guarantee the same tree**: `<p><div></div></p>`
   passes `Validate()`.  This is fixed by layer 4.

## Open Questions

1. Comments: the HTML5-exact rule, or the simpler XML rule (no `--`)?
1. Spaces around `=`: allow them (current behavior, like HTML5), or require
   the canonical `x=y`?
1. Which named entities go on the short list?
1. Content models: only the "parse-safe" tightenings, or also HTML5
   conformance, like no `<div>` in `<span>`?  Parse-safe is what the
   guarantee needs.
1. `<svg>` and `<math>`: when we need them, add a "foreign" mode to the tree
   checker.  Inside it, `/>` is allowed on any element, there are only
   balance checks, and these are errors: HTML "breakout" tags like `<p>` and
   `<div>` (which close the `<svg>` in HTML5), `<script>`, `<style>`, and
   `<foreignObject>`.  Or link to external files, e.g.
   `<img src="drawing.svg">` or `<object data="drawing.svg">`.
1. Should `Read()` raise `LexError` itself, instead of returning `Invalid`?
   And should the lexer expose the token start position, instead of every
   caller tracking `pos`?

## Plan

1. Lexer fixes: NUL, case-insensitive raw text end tags, `right_pos`, and the
   short entity list.
1. In `Validate()`, allow `/>` only on void elements.
1. The `html5lib` oracle, run on the unit tests and the corpus.
1. The tree checker, starting with parse-safe rules for `<p>`, lists, tables,
   and headings.  The corpus will show which rules our docs use.
1. Replace `Validate()` with the tree checker.
1. APIs: element ranges, then streaming CSS selectors.

## Related

- [htm8.md](htm8.html) - goals and overview
- [ysh-doc-processing.html](ysh-doc-processing.html)
- WHATWG HTML Standard, section 13.2: Parsing HTML documents
