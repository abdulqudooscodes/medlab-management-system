// Search and 10-per-page for long tables
document.querySelectorAll('.content table').forEach(function (table) {
  var body = table.tBodies[0];
  if (!body || table.hasAttribute('data-plain') || body.rows.length <= 10) return;
  var rows = Array.from(body.rows), size = 10, page = 0;
  var text = rows.map(function (row) {
    return Array.from(row.cells).map(function (cell) {
      var copy = cell.cloneNode(true);
      copy.querySelectorAll('form').forEach(function (f) { f.remove(); });
      return copy.textContent;
    }).join(' ').toLowerCase();
  });
  var box = table.closest('.table-container') || table;
  var search = document.createElement('input');
  search.type = 'search';
  search.placeholder = 'Search...';
  search.setAttribute('aria-label', 'Search table');
  search.style.cssText = 'width:100%;box-sizing:border-box;margin:0 0 12px';
  var pager = document.createElement('div');
  pager.style.cssText = 'display:flex;gap:12px;align-items:center;justify-content:center;margin-top:12px';
  var prev = document.createElement('button'), next = document.createElement('button'), info = document.createElement('span');
  prev.type = next.type = 'button';
  prev.className = next.className = 'primary-btn';
  prev.textContent = 'Previous';
  next.textContent = 'Next';
  pager.append(prev, info, next);
  box.before(search);
  box.after(pager);
  function show() {
    var q = search.value.trim().toLowerCase();
    var found = rows.filter(function (r, i) { return text[i].includes(q); });
    var pages = Math.max(1, Math.ceil(found.length / size));
    page = Math.min(page, pages - 1);
    var visible = found.slice(page * size, (page + 1) * size);
    rows.forEach(function (r) {
      if (visible.includes(r)) r.style.removeProperty('display');
      else r.style.setProperty('display', 'none', 'important');
    });
    info.textContent = found.length ? 'Page ' + (page + 1) + ' of ' + pages : 'No match';
    prev.disabled = page === 0;
    next.disabled = page >= pages - 1;
  }
  search.addEventListener('input', function () { page = 0; show(); });
  prev.addEventListener('click', function () { page--; show(); });
  next.addEventListener('click', function () { page++; show(); });
  show();
});
