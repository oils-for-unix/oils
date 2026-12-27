// The dir pages of doctools/src_tree.py have 2 views of the listings:
//
// - Compact, the default
// - Details, which has tables that you can sort, like test/wild_report.py and
//   table-sort-end-many in web/table/html.sh.
//
// Depends on ajax.js and table/table-sort.js.  The view and sort order are in
// the URL, like #view=details&t:files=0d.  (CSS :target can't show the view,
// like #source on Markdown pages, because the URL has the sort order too.)

var gUrlHash = new UrlHash(location.hash);
var gTableStates = {};

// body.details shows the Details view; see web/src-tree.css
function updateView(urlHash) {
  var details = urlHash.get('view') === 'details';
  document.body.className = details ? 'details' : '';
}

// Links to other dir pages keep this page's URL hash: the view and sort
// order, like osh/index.html#view=details&t:files=0d.  These are the
// listings and the breadcrumb.  We rewrite the href, rather than handle the
// click, so opening a link in a new tab and copying it work too.
function updateDirLinks() {
  var links = document.querySelectorAll('a[href]');
  for (var i = 0; i < links.length; ++i) {
    var a = links[i];
    var href = a.getAttribute('href');
    var path = href.split('#')[0];
    if (/(^|\/)index\.html$/.test(path)) {
      a.setAttribute('href', path + location.hash);
    }
  }
}

function initDirPage() {
  var statusElem = document.getElementById('status');

  var tables = [];
  var ids = ['dirs', 'files'];  // in DIR_BODY_T
  for (var i = 0; i < ids.length; ++i) {
    var elem = document.getElementById(ids[i]);
    if (elem) {
      tables.push(elem);
    }
  }
  makeTablesSortable(gUrlHash, tables, gTableStates);
  updateTables(gUrlHash, gTableStates, statusElem);
  updateView(gUrlHash);
  updateDirLinks();

  window.onhashchange = function() {
    gUrlHash.reset(location.hash);
    updateTables(gUrlHash, gTableStates, statusElem);
    updateView(gUrlHash);
    updateDirLinks();
  };
}

document.addEventListener('DOMContentLoaded', initDirPage);
