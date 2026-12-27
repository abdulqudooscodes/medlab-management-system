// Keeps all text readable on every page and in light, dark and glass modes.
// A colour keeps its shade and is only made darker or lighter when it is faint.
(function () {
  var root = document.documentElement, done = [], timer;
  var style = document.createElement('style');
  style.textContent = '::placeholder{color:inherit!important;opacity:.75!important}' +
    '.ct-off *{transition:none!important}' +
    // White labels on coloured pie slices get a dark edge.
    'svg text[style*="#fff"]{paint-order:stroke;stroke:#0b1b2e;stroke-width:2.5px;stroke-linejoin:round}';
  document.head.appendChild(style);

  function colours(s) {
    return (s.match(/(rgba?|color)\([^()]*\)/g) || []).map(function (c) {
      var m = c.replace('color(srgb', '').match(/[\d.]+(e-?\d+)?/g).map(Number);
      var k = c.indexOf('color(') === 0 ? 255 : 1;
      return [m[0] * k, m[1] * k, m[2] * k, m[3] === undefined ? 1 : m[3]];
    });
  }
  function lum(c) {
    var v = c.slice(0, 3).map(function (x) { x /= 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); });
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2];
  }
  function ratio(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); }
  function mix(top, under, a) { return [0, 1, 2].map(function (i) { return top[i] * a + under[i] * (1 - a); }); }
  function worst(colour, backs) { return Math.min.apply(null, backs.map(function (b) { return ratio(colour, b); })); }

  /* Every colour that can be behind the element (a gradient has several). */
  function backgrounds(el) {
    var layers = [];
    for (; el; el = el.parentElement) {
      var s = getComputedStyle(el);
      if (s.backgroundImage.indexOf('url(') > -1) return null;   // text on a photo
      var stops = colours(s.backgroundImage).filter(function (c) { return c[3] > 0; });
      var solid = colours(s.backgroundColor).filter(function (c) { return c[3] > 0; });
      if (stops.length) layers.push(stops);
      if (solid.length) layers.push(solid);
      if ((solid.length && solid[0][3] === 1) ||
          (stops.length && colours(s.backgroundImage).every(function (c) { return c[3] === 1; }))) break;
    }
    var backs = [root.dataset.glass ? [6, 32, 31] : root.dataset.theme === 'dark' ? [15, 30, 50] : [244, 247, 249]];
    layers.reverse().forEach(function (layer) {
      var next = [];
      layer.forEach(function (c) { backs.forEach(function (u) { next.push(mix(c, u, c[3])); }); });
      next.sort(function (a, b) { return lum(a) - lum(b); });
      // The darkest, middle and lightest are enough.
      backs = [next[0], next[next.length >> 1], next[next.length - 1]];
    });
    return backs;
  }

  function readable(el) {
    var s = getComputedStyle(el), svg = el instanceof SVGElement;
    if ((s.webkitBackgroundClip || s.backgroundClip) === 'text') return null;
    var fg = colours(svg ? s.fill : s.color)[0], backs = fg && fg[3] > 0 && backgrounds(el);
    if (!backs) return null;
    var colour = mix(fg, backs[1], fg[3]);
    if (worst(colour, backs) >= 4.5) return null;
    var best = colour, score = 0;
    [[0, 0, 0], [255, 255, 255]].forEach(function (target) {
      var next = colour;
      for (var a = .1; a <= 1.01 && worst(next, backs) < 4.6; a += .1) next = mix(target, colour, Math.min(a, 1));
      if (worst(next, backs) > score) { best = next; score = worst(next, backs); }
    });
    return [el, svg ? 'fill' : 'color', 'rgb(' + best.map(Math.round).join(',') + ')'];
  }

  function run() {
    root.classList.add('ct-off');
    done.forEach(function (d) { d[0].style.removeProperty(d[1]); });
    var changes = [];
    document.querySelectorAll('body *').forEach(function (el) {
      var field = el.matches('input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=hidden]),select,textarea');
      var own = field || Array.prototype.some.call(el.childNodes, function (n) { return n.nodeType === 3 && n.textContent.trim(); });
      if (!own || el.closest('option, #intro, style, script') || el.matches('svg title') ||
          (el.matches('svg text') && /#fff/.test(el.getAttribute('style') || ''))) return;
      var change = readable(el);
      if (change) changes.push(change);
    });
    changes.forEach(function (c) { c[0].style.setProperty(c[1], c[2], 'important'); });
    done = changes;
    void root.offsetWidth;
    root.classList.remove('ct-off');
  }
  function later() { clearTimeout(timer); timer = setTimeout(run, 250); }
  new MutationObserver(later).observe(root, { attributes: true, attributeFilter: ['data-theme', 'data-glass'] });
  new MutationObserver(later).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'open', 'hidden'] });
  document.addEventListener('click', later);
  document.addEventListener('animationend', later);
  window.addEventListener('load', later);
  window.medlabContrast = { run: run, faint: function () {
    return [].filter.call(document.querySelectorAll('body *'), function (el) {
      return [].some.call(el.childNodes, function (n) { return n.nodeType === 3 && n.textContent.trim(); }) &&
        el.getClientRects().length && !el.closest('option, style, script, #intro') &&
        !(el.matches('svg text') && /#fff/.test(el.getAttribute('style') || '')) && readable(el);
    }).map(function (el) { return el.tagName + '.' + el.getAttribute('class') + ' ' + el.textContent.trim().slice(0, 25); });
  } };
})();
