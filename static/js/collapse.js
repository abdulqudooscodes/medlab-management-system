// The main list starts open; other sections open when their heading is clicked.
(function () {
  var key = 'open:' + location.pathname, saved = null;
  try { saved = JSON.parse(sessionStorage.getItem(key)); } catch (e) {}
  var heads = [];
  document.querySelectorAll('.card, .recent-section, .result-entry-section').forEach(function (box) {
    var title = box.querySelector('h2');
    if (!title || title.closest('.card, .recent-section, .result-entry-section') !== box) return;
    while (title.parentElement !== box) title = title.parentElement;
    heads.push(title);
  });
  // A page with one section stays open.
  if (heads.length < 2) return;
  document.querySelectorAll('.card form > h3').forEach(function (h) { heads.push(h); });
  // First visit: open the first section that holds a list.
  if (!Array.isArray(saved)) {
    var first = heads.findIndex(function (h) { return h.parentElement.querySelector('table'); });
    saved = first > -1 ? [first] : [0];
  }
  heads.forEach(function (h, i) {
    var box = h.parentElement;
    box.classList.add('fold');
    h.classList.add('fold-head');
    h.tabIndex = 0;
    h.setAttribute('role', 'button');
    function set(open) {
      box.classList.toggle('open', open);
      h.setAttribute('aria-expanded', open);
    }
    function toggle() {
      set(!box.classList.contains('open'));
      var list = [];
      heads.forEach(function (x, n) { if (x.parentElement.classList.contains('open')) list.push(n); });
      try { sessionStorage.setItem(key, JSON.stringify(list)); } catch (e) {}
    }
    set(saved.indexOf(i) > -1);
    h.addEventListener('click', toggle);
    h.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); }
    });
    // Open a closed section if it holds a field that still needs filling.
    box.addEventListener('invalid', function () { set(true); }, true);
  });
  var css = document.createElement('style');
  css.textContent = '.fold>.fold-head{cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:12px}' +
    '.fold>.fold-head::after{content:"+";margin-left:auto;font-size:1.4em}.fold.open>.fold-head::after{content:"\\2212"}' +
    '.fold:not(.open)>:not(.fold-head){display:none!important}.fold:not(.open)>.fold-head{margin-bottom:0}';
  document.head.appendChild(css);
})();
