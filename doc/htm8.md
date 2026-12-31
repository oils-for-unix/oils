---
in_progress: yes
default_highlighter: oils-sh
---

HTM8 - An HTML5 Subset that Allows Fast and Correct Processing
=================================

Goals:

- Efficiently implement Oils doc processing in the **pull style**.
  - The SAX interface is awkward because you "lose the stack" (Python's HTMLParser)
  - DOM interfaces allocate too much.
  - The pull interface is natural.  It's also close to "zero allocation" in
    many cases.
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

- Test the "Fixed point" of "browser serialization of DOM"
- Add the "tree regex grammar" that enforces `<table><tbody>` and such
- Canonicalizer, respecting whitespace for `<pre> <textarea>` etc.
- Whitespace-insensitive differ

<div id="toc">
</div> 

## Structure of an HTM8 Doc

### Tags - Open, Close, Self-Closing

1. Open `<a>`
1. Close `</a>`
1. StartEnd `<img/>`

HTML5 doesn't have the notion of self-closing tags.  Instead, it silently ignores
the trailing `/`.

We are bringing it back for humans, because we think it's too hard for people
to remember the 16 void elements.

And unbalanced tags cause visual bugs that are hard to debug.  It would
be better to get an error **earlier**.

### Attributes - Quotes optional

5 closely related Syntaxes

1. Missing `<a missing>`
1. Empty `<a empty=>`
1. Unquoted `<a href=foo>`
1. Double Quoted `<a href="foo">`
1. Single Quoted `<a href='foo'>`

Note: `<a href=/>` is is ambiguous, and can be rejected with
`no_ambiguous_slash`.

### Text - Regular or CDATA

#### Regular Text

- Any UTF-8 text.
- Generally, `& < > " '` should be escaped as `&amp; &lt; &gt; &quot; &apos`.

But we are lenient and allow raw `>` between tags:

    <p> foo > bar </p>

and raw `<` inside tags:

    <span foo="<" > foo </span>

#### CDATA

Like HTML5, we support explicit `<![CDATA[`, even though it's implicit in the
tags.

### Escaped Chars - named, decimal, hex

1. `&amp;` - named
1. `&#999;` - decimal
1. `&#xff;` - hex


### HTML comments

1. `<!-- -->`

### Declarations

- `<!DOCTYPE html>` from HTML5

## Special Rules For Specific HTML Tags

### `<script>` and `<style>` are Leaf Tags with Special Lexing

- `<script> <style>`

Note: we still have CDATA for compatibility.

### 16 VOID Tags Don't Need Close Tags (Special Parsing)

- `<source> ...`


## Errors

### Notes on Leniency

- unescaped `&` is allowed, unlike XML
  - it's very common in `<a href="?foo=42&bar=99">`
  - It's lexed as BadAmpersand, in case you want to fix it for XML.  Although
    we don't do that for < and > consistently.

### What are some examples of syntax errors?

- `<script></SCRIPT>` isn't matched
  - the begin and end tags must match exactly, like `<SCRipt></SCRipt>`
  - likewise for `<style>`

- NUL bytes aren't allowed - currently due to re2c sentinel.  Two options:
  1. Make it a syntax error - like JSON8
  1. we could have a reprocessing pass to convert it to the Unicode replacement
     char?  I think that HTML might mandate that
- Encodings other than UTF-8.  HTM8 is always UTF-8.
- Unicode Tag names and attribute names.
  - This is allowed in HTML5 and XML.
  - We leave those out for simpler lexing.  Text and attribute values may be unicode.

- `<a href=">">` - no literal `>` inside quotes
  - HTML5 handles it, but we want to easily scan the "top level" structure of the doc
  - And it doesn't appear to be common in our testdata
  - TODO: we will handle `<a href="&">`

HTML notes:

There are 5 kinds of tags:

- Normal HTML tags
- RCDATA for `<title> <textarea>`
- RAWTEXT `<style> <xmp> <iframe>` ?

and we have

- CDATA `<script>`
  - TODO: we need a test case for `</script>` in a string literal?
- Foreign `<math> <svg>`  - XML syntax

## Under the Hood - Regular Languages, Algebraic Data Types

That is, we use exhaustive reasoning

It's meant to be easy to implement.

### 2 Layers of Lexing

1. Tags, text, comments, etc.
1. Attributes inside a tag, like `href="foo"`

Both layers are lexed eagerly, by `Lexer.Read()`.  So the lexer, not the
caller, decides where a tag ends, e.g. with `<a title="x > y">`.

### 4 Regular Expressions

Using re2c as the "choice" primitive.

1. Lexer
1. NAME lexer
1. Begin VALUE lexer
1. Quoted value lexer - for decoding `<a href="&amp;">`

## Algorithms

### What Do You Use This for?

- Stripping comments
- Adding TOC
- Syntax highlighting code
- Adding links shortcuts
- ul-table

TODO:

- DOM API  on top of it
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
  - lex just the top level
  - lex both levels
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

### Emitting HTM8 as HTML5

Just emit it!  This always works, by design.

## Related

- [ysh-doc-processing.html](ysh-doc-processing.html)
- [table-object-doc.html](table-object-doc.html)


## Brainstorming / TODO

### Foreign XML with `<svg>` and `<math>` ?

`<svg>` and `<math>` are foreign XML content.

We might want to support this.

- So I can just switch to XML mode in that case
- TODO: we need a test corpus for this!
- maybe look for wikipedia content
- can we also just disallow these?  Can you make these into external XML files?

This is one way:

    <object data="math.xml" type="application/mathml+xml"></object>
    <object data="drawing.xml" type="image/svg+xml"></object>

Then we don't need special parsing?
