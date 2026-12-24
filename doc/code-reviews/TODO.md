TODO from Code Reviews
======================

## Stale CSS in Safari after a deploy (2026-12-27)

On iPad Safari, the Outline showed up *below* the code on
`shxa-src-tree/boxshot/boxshot.sh.html`, instead of to the right.  It worked
in a private tab.

Cause: Safari reused an old cached `src-tree.css` with the new HTML.  The old
CSS made the grid with `.page:has(> .right)`; the new HTML has
`class="page with-outline"` and `<aside class="side">`, so there was no grid.
Caddy sends `ETag` and `Last-Modified`, but no `Cache-Control`, so Safari
decides by itself how long to reuse a file without asking the server.

Fixes, both small:

1. Caddy: `header /www/* Cache-Control no-cache`.  Safari still caches, but
   revalidates every time, and gets a cheap 304 if nothing changed.  This
   covers stale HTML and stale CSS.
2. Generator: link to `src-tree.css?v=<short hash of the file>`, so a new
   deploy always means a new CSS URL, even behind caches we don't control.

Related: stale pages for deleted files stay in the output dir, because
`publish-oils` and `highlight-other-repo` copy into the existing dir.  Old
HTML with new CSS breaks the same way.  An attempt to build in a new dir and
swap it in was reverted; if we retry, strip a trailing `/` from the dest
and build the new tree under `_tmp/`.

To clear the cache on an iPad: Settings > Apps > Safari > Advanced > Website
Data, then delete the site.  Or open a private tab.
