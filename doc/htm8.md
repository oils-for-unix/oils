---
in_progress: yes
default_highlighter: oils-sh
---

HTM8 - An HTML5 Subset that Allows Fast and Correct Processing
=================================

(Note: some parts edited by Claude.  TODO: Make this doc publishable.)

Goals:

- Efficiently implement Oils doc processing in the **pull style**.
  - The SAX interface is awkward because you "lose the stack" (Python's HTMLParser)
  - DOM interfaces allocate too much.
  - The pull interface is natural.  It's also close to "zero allocation" in
    many cases.  It allows lossless processing (i.e. that preserves
    whitespace), which is often useful for "golden tests".
  - Our doc toolchain has many stages (TOC generation, syntax highlighting,
    split into "help cards", etc.).  So we want to write "doc pipelines" with
    many passes, which are still fast.
- Easy to remember for humans
  - Unlike HTML5, HTM8 has **syntax errors**.  For example, this is a bug: `<li><li>`
  - There is a fixed list of tags to remember, like `htm8_util.VOID_ELEMENTS`
- Easy to implement
  - ~700 lines of regular languages and Python.  It's basically the "Oils
    style" of parsing.
- Implementing correct safety algorithms for HTM8 should be easier than for
  HTML5:
  - Contextual auto-escaping like Go's html/template - WITHOUT parser differentials
  - An efficient filter for user-generated HTML, e.g. what Github and Stack
    Overflow do

Currently, all of Oils docs are parsed and processed with it.  We would like to
"lift it up" into an API for YSH users.

Other:

- Zero-alloc CSS-style queries?

TODO:

- Canonicalizer, respecting whitespace for `<pre> <textarea>` etc.
- Whitespace-insensitive differ

The design of the full language, with known bugs and open questions, is in
[htm8_plan.md](htm8_plan.html).

<div id="toc">
</div> 

## Syntax Summary

This is a short reference.  See [htm8_plan.md](htm8_plan.html) for the exact
rules.

### Tags

1. Open `<a>`
1. Close `</a>`
1. Self-closing `<img/>`, only for the 13 void elements

The void elements are `area base br col embed hr img input link meta source
track wbr`.  They don't need a close tag: `<br>` and `<br/>` are both OK.

HTML5 ignores a trailing `/` on other elements, so `<div/>` is an error.

Unbalanced tags cause visual bugs that are hard to debug.  It's better to get
an error **earlier**.

### Attributes - Quotes Optional

1. Missing `<input disabled>`
1. Unquoted `<a href=foo>`
1. Double Quoted `<a href="foo">`
1. Single Quoted `<a href='foo'>`

`<a href=/>` is ambiguous, so it's an error.  Use `<a href="/">`.

### Text

- Any UTF-8 text.
- `&` and `<` should be escaped as `&amp;` and `&lt;`.

But we are lenient and allow raw `>` between tags:

    <p> foo > bar </p>

and raw `<` and `>` in quoted attribute values:

    <span title="a < b"> foo </span>

### Character References - Named, Decimal, Hex

1. `&amp;` - named, from a short list
1. `&#999;` - decimal
1. `&#xff;` - hex

### Comments

- `<!-- -->`

### Doctype

- `<!DOCTYPE html>`

### `<script>` and `<style>` Contain Raw Text

Their content isn't markup.  It runs until `</script>` or `</style>`.

## Under the Hood - Regular Languages, Algebraic Data Types

That is, we use exhaustive reasoning.  It's meant to be easy to implement.

### 2 Layers of Lexing

1. Tags, text, comments, etc.
1. Attributes inside a tag, like `href="foo"`

Both layers are lexed eagerly, by `Lexer.Read()`.  So the lexer, not the
caller, decides where a tag ends, e.g. with `<a title="x > y">`.

### Regular Expressions

The lexers are lists of regular expressions, with the first match winning:

1. `HTM8_LEX` - tags, text, comments, etc.
1. `A_NAME_LEX` - attribute names
1. `A_VALUE_LEX` - the start of an attribute value
1. `QUOTED_VALUE_LEX` - finds the end of a quoted value

`CHAR_LEX` for character references is shared.

They currently use Python's `re` module.  The end of the string acts like a
NUL terminator, so they can be ported to re2c.

## Algorithms

### What Do You Use This for?

All of the Oils docs, and the oils.pub and oilshell.org sites, are processed
with HTM8:

- Stripping comments
- Adding a TOC
- Syntax highlighting code
- Link shortcuts like `$xref`
- ul-table
- Splitting the reference into "help cards" for the `help` builtin
- Extracting code blocks
- Checking for stray backticks (`doctools/fmt_check.py`)
- Rendering the source tree

TODO:

- DOM API on top of it
  - node.elementsByTag('p')
  - node.elementsByClassName('left')
  - node.elementByID('foo')
  - innerHTML() outerHTML()
  - tag attrs
  - low level:
    - outerLeft, outerRight, innerLeft, innerRight
- CSS Selectors - `querySelectorAll()`
- sed-like model

### List of Algorithms

- Lexing/Parsing
  - match tags - this is the level for value.Htm8Frag?
- sed-like
  - sed-like replacement of DOM Tree or element - e.g. Oils TOC
- Structured
  - convert to DOMTree
  - lazy selection by tag, or attr (id= and class=)
  - lazy selection by CSS selector expression
  - untrusted HTML filter, e.g. like StackOverflow / Reddit
    - this is Safe HTM8
    - should have a zero alloc way to support this, with good errors?
      - I think most of them silently strip data

## Related

- [htm8_plan.md](htm8_plan.html) - design of the full language
- [ysh-doc-processing.html](ysh-doc-processing.html)
- [table-object-doc.html](table-object-doc.html)

`<svg>` and `<math>` aren't supported yet.  One way to use them is with
external files:

    <object data="math.xml" type="application/mathml+xml"></object>
    <object data="drawing.svg" type="image/svg+xml"></object>
