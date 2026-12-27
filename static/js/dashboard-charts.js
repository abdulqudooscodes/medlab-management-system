(function () {
  var holder = document.getElementById("chart-data");
  if (!holder) return;
  var data = JSON.parse(holder.textContent), ns = "http://www.w3.org/2000/svg";
  var COLORS = ["#2f80ff", "#19d3cf", "#8b6cff", "#ffb648", "#ff6b8a", "#5ad67d"];

  function el(parent, tag, attrs, text) {
    var svg = tag.charAt(0) === "@";
    var node = svg ? document.createElementNS(ns, tag.slice(1)) : document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (text !== undefined) node.textContent = text;
    parent.appendChild(node);
    return node;
  }
  function sum(rows) { return rows.reduce(function (t, r) { return t + r[1]; }, 0); }
  function max(values) { return Math.max.apply(null, [1].concat(values)); }
  function svg(box, h, w) { return el(box, "@svg", { viewBox: "-14 0 " + (w || 428) + " " + h }); }
  /* Draw line and bar charts as wide as their card, so they do not grow tall. */
  function width(box) { return Math.max(428, box.clientWidth); }
  /* 220 unless the admin typed a card height; then fill what is left of the card. */
  function height(box) {
    return getComputedStyle(box).getPropertyValue("--sized") ? Math.max(110, box.clientHeight - 4) : 220;
  }
  function label(s, x, y, text, anchor) { el(s, "@text", { x: x, y: y, "text-anchor": anchor || "middle" }, text); }
  function tip(node, text) { el(node, "@title", {}, text); }

  function columns(box, rows, every) {
    var H = height(box), w = width(box), s = svg(box, H, w), top = max(rows.map(function (r) { return r[1]; })), step = (w - 44) / rows.length;
    rows.forEach(function (r, i) {
      var h = r[1] / top * (H - 48), x = 8 + i * step;
      tip(el(s, "@rect", { x: x + step * .18, y: H - 30 - h, width: step * .64, height: Math.max(h, 2), rx: 3, fill: "url(#neo)" }), r[0] + ": " + r[1]);
      if (i % every === 0) label(s, x + step / 2, H - 10, r[0].length > 9 ? r[0].slice(0, 8) + "…" : r[0]);
      if (rows.length <= 8 || r[1] > 0) label(s, x + step / 2, H - 37 - h, r[1]);
    });
  }
  function area(box, rows, every) {
    var H = height(box), w = width(box), s = svg(box, H, w), top = max(rows.map(function (r) { return r[1]; }));
    var p = rows.map(function (r, i) { return [16 + i * (w - 60) / (rows.length - 1), H - 30 - r[1] / top * (H - 50)]; });
    var d = p.reduce(function (d, q, i) {
      if (!i) return "M" + q;
      var a = p[i - 1], m = (a[0] + q[0]) / 2;
      return d + " C" + m + "," + a[1] + " " + m + "," + q[1] + " " + q;
    }, "");
    el(s, "@path", { d: d + " L" + (w - 44) + "," + (H - 30) + " L16," + (H - 30) + "Z", fill: "url(#fade)" });
    el(s, "@path", { d: d, fill: "none", stroke: "url(#neo)", "stroke-width": 3 });
    rows.forEach(function (r, i) {
      tip(el(s, "@circle", { cx: p[i][0], cy: p[i][1], r: 4, "class": "dot" }), r[0] + ": " + r[1]);
      if (i % every === 0) label(s, p[i][0], H - 10, r[0]);
    });
  }
  function meters(box, rows, money) {
    var top = max(rows.map(function (r) { return r[1]; }));
    rows.forEach(function (r) {
      var line = el(box, "div", { "class": "meter-row" });
      el(line, "span", {}, r[0]);
      el(line, "b", {}, (money ? "PKR " : "") + r[1].toLocaleString("en-US"));
      el(el(line, "div"), "i", { style: "width:" + r[1] / top * 100 + "%" });
    });
  }
  function ring(s, cx, cy, radius, parts, width) {
    el(s, "@circle", { cx: cx, cy: cy, r: radius, "class": "track", "stroke-width": width });
    var off = 0;
    parts.forEach(function (p) {
      if (!p[0]) return;
      tip(el(s, "@circle", { cx: cx, cy: cy, r: radius, fill: "none", stroke: p[1], "stroke-width": width, pathLength: 100,
        "stroke-dasharray": p[0] + " 100", "stroke-dashoffset": -off, transform: "rotate(-90 " + cx + " " + cy + ")" }), p[2]);
      off += p[0];
    });
  }
  function legend(s, rows, total) {
    var top = 104 - rows.length * 14;
    rows.forEach(function (r, i) {
      var y = top + i * 28;
      el(s, "@rect", { x: 212, y: y, width: 12, height: 12, rx: 4, style: "fill:" + COLORS[i % 6] + "!important" });
      label(s, 232, y + 10, r[0] + "  " + r[1] + " (" + Math.round(r[1] / total * 100) + "%)", "start");
    });
  }
  /* A full pie when hole is 0, a ring with the total in the middle otherwise. */
  function slices(box, rows, hole) {
    var s = svg(box, 200), total = sum(rows), turn = -Math.PI / 2, cx = 96, cy = 100, out = 92;
    function at(radius, angle) { return (cx + radius * Math.cos(angle)) + "," + (cy + radius * Math.sin(angle)); }
    rows.forEach(function (r, i) {
      if (!r[1]) return;
      /* A single slice stops just short of a full turn so that it still draws. */
      var size = Math.min(r[1] / total, .9999) * Math.PI * 2, end = turn + size, big = size > Math.PI ? 1 : 0;
      var d = "M" + at(out, turn) + " A" + out + "," + out + " 0 " + big + " 1 " + at(out, end) +
        (hole ? " L" + at(hole, end) + " A" + hole + "," + hole + " 0 " + big + " 0 " + at(hole, turn) : " L" + cx + "," + cy) + "Z";
      tip(el(s, "@path", { d: d, "class": "slice", style: "fill:" + COLORS[i % 6] }), r[0] + ": " + r[1]);
      if (size > .35) {
        var mid = turn + size / 2, where = at(hole ? (out + hole) / 2 : out * .62, mid).split(",");
        el(s, "@text", { x: where[0], y: +where[1] + 4, "text-anchor": "middle", style: "fill:#fff!important;font-weight:700" },
          Math.round(r[1] / total * 100) + "%");
      }
      turn = end;
    });
    if (hole) {
      el(s, "@text", { x: cx, y: cy + 4, "text-anchor": "middle", "class": "big" }, total);
      label(s, cx, cy + 22, "total");
    }
    legend(s, rows, total);
  }
  var draw = {
    daily: function (b) { columns(b, data.daily, 6); },
    rings: function (b) {
      var s = svg(b, 180);
      data.rings.forEach(function (r, i) {
        var x = 67 + i * 133;
        ring(s, x, 75, 50, [[r[1], "url(#neo)", r[0] + ": " + r[1] + "%"]], 11);
        el(s, "@text", { x: x, y: 83, "text-anchor": "middle", "class": "big" }, r[1] + "%");
        label(s, x, 150, r[0]);
        label(s, x, 168, r[2]);
      });
    },
    stages: function (b) { meters(b, data.stages); },
    tests: function (b) { meters(b, data.tests); },
    specimens: function (b) { slices(b, data.specimens, 0); },
    gender: function (b) { slices(b, data.gender, 56); },
    ages: function (b) { area(b, data.ages, 1); },
    hours: function (b) { area(b, data.hours, 3); },
    weekdays: function (b) { columns(b, data.weekdays, 1); },
    value: function (b) { meters(b, data.value, true); },
    turnaround: function (b) {
      var v = data.turnaround;
      if (!v.length) return;
      var H = height(b), w = width(b), s = svg(b, H, w), top = max(v);
      [0, .5, 1].forEach(function (f) {
        var y = H - 30 - f * (H - 50);
        el(s, "@line", { x1: 36, x2: w - 36, y1: y, y2: y, "class": "grid" });
        label(s, 30, y + 4, Math.round(top * f) + "h", "end");
      });
      v.forEach(function (h, i) {
        tip(el(s, "@circle", { cx: 44 + i * (w - 88) / Math.max(v.length - 1, 1), cy: H - 30 - h / top * (H - 50), r: 4.5, "class": "dot" }), h + " hours");
      });
      label(s, w / 2 - 14, H - 10, "Oldest → newest verified results");
    }
  };
  var defs = el(el(document.body, "@svg", { width: 0, height: 0, style: "position:absolute" }), "@defs");
  [["neo", 1, 1], ["fade", .5, .03]].forEach(function (g) {
    var grad = el(defs, "@linearGradient", { id: g[0], x1: 0, y1: 0, x2: 0, y2: 1 });
    el(grad, "@stop", { offset: 0, "stop-color": "#19d3cf", "stop-opacity": g[1] });
    el(grad, "@stop", { offset: 1, "stop-color": "#2f80ff", "stop-opacity": g[2] });
  });
  document.querySelectorAll("[data-chart]").forEach(function (box) {
    var key = box.dataset.chart, rows = data[key];
    if (!rows.length || (key !== "rings" && typeof rows[0] === "object" && !sum(rows))) el(box, "p", {}, "No data yet");
    else draw[key](box);
  });
})();
