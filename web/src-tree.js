// The _index_details.html pages of hufs/src_tree.py have tables of dirs
// and files that you can sort, by clicking a heading.
//
// Depends on ajax.js and table/table-sort.js.  The sort order is in the URL,
// like #t:files=1d, so the back button and links work.
//
// (Written by Claude, based on other table-sort.js users.)

var gUrlHash = new UrlHash(location.hash);
var gTableStates = {};

function initDetailsPage() {
  var statusElem = document.getElementById('status');

  var tables = [];
  var ids = ['dirs', 'files'];  // in DETAILS_BODY_T
  for (var i = 0; i < ids.length; ++i) {
    var elem = document.getElementById(ids[i]);
    if (elem) {
      tables.push(elem);
    }
  }
  makeTablesSortable(gUrlHash, tables, gTableStates);
  updateTables(gUrlHash, gTableStates, statusElem);

  window.onhashchange = function() {
    gUrlHash.reset(location.hash);
    updateTables(gUrlHash, gTableStates, statusElem);
  };
}

document.addEventListener('DOMContentLoaded', initDetailsPage);
