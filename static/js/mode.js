/* Dark / light switch, sortable tables, auto-hiding success messages */
(function () {
    const root = document.documentElement;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "theme-switch";
    const modes = ["light", "dark", "glass"];
    const labels = { light: "☀ White mode", dark: "☾ Dark mode", glass: "◈ Glassmorphism mode" };
    function mode() { return root.dataset.glass ? "glass" : root.dataset.theme === "dark" ? "dark" : "light"; }
    function paint() {
        button.textContent = labels[mode()];
        button.title = "Theme: " + mode() + " (click to change)";
    }
    button.addEventListener("click", function () {
        const next = modes[(modes.indexOf(mode()) + 1) % modes.length];
        root.dataset.theme = next === "light" ? "light" : "dark";
        if (next === "glass") root.dataset.glass = savedColor(); else delete root.dataset.glass;
        try { localStorage.setItem("medlab-theme", next); } catch (e) {}
        paint();
    });
    paint();
    const account = document.querySelector(".user-account");
    (document.querySelector(".sidebar") || document.body).appendChild(button);

    // Glassmorphism colours
    function savedColor() {
        try { return localStorage.getItem("medlab-glass") || "teal"; } catch (e) { return "teal"; }
    }
    const picker = document.createElement("div");
    picker.className = "glass-colors";
    const names = { teal: "Teal", blue: "Blue", grey: "Smoke grey" };
    function mark() {
        Array.from(picker.children).forEach(function (dot) {
            dot.setAttribute("aria-pressed", String(dot.dataset.color === savedColor()));
        });
    }
    Object.keys(names).forEach(function (color) {
        const dot = document.createElement("button");
        dot.type = "button";
        dot.dataset.color = color;
        dot.title = names[color] + " glass";
        dot.setAttribute("aria-label", dot.title);
        dot.addEventListener("click", function () {
            try { localStorage.setItem("medlab-glass", color); } catch (e) {}
            root.dataset.glass = color;
            mark();
        });
        picker.appendChild(dot);
    });
    mark();
    button.after(picker);
    // Where the mode button floats (login, patient portal), keep the colours beside it.
    function place() {
        const floating = getComputedStyle(button).position !== "static" && getComputedStyle(button).position !== "relative";
        picker.classList.toggle("floating", floating);
        picker.style.visibility = button.getBoundingClientRect().width ? "" : "hidden";
        if (!floating) return;
        const box = button.getBoundingClientRect();
        const below = box.top < window.innerHeight / 2;
        picker.style.top = (below ? box.bottom : box.top - 36) + "px";
        picker.style.right = (document.documentElement.clientWidth - box.right) + "px";
    }
    button.addEventListener("click", function () { setTimeout(place, 0); });
    window.addEventListener("resize", place);
    window.addEventListener("load", place);
    setTimeout(place, 0);
    new ResizeObserver(place).observe(button);
    document.addEventListener("transitionend", place);

    document.querySelectorAll(".content table").forEach(function (table) {
        const body = table.tBodies[0];
        if (!body || body.querySelector("[colspan]")) return;
        table.querySelectorAll("thead th").forEach(function (th, i) {
            if (/action/i.test(th.textContent)) return;
            th.classList.add("sortable");
            th.tabIndex = 0;
            function sort() {
                const up = th.getAttribute("aria-sort") !== "ascending";
                table.querySelectorAll("th").forEach(function (h) { h.removeAttribute("aria-sort"); });
                th.setAttribute("aria-sort", up ? "ascending" : "descending");
                Array.from(body.rows).sort(function (a, b) {
                    const x = a.cells[i].textContent.trim(), y = b.cells[i].textContent.trim();
                    const dx = Date.parse(x), dy = Date.parse(y);
                    const r = /^\d{1,2} \w{3}/.test(x) && dx && dy ? dx - dy : x.localeCompare(y, undefined, { numeric: true });
                    return up ? r : -r;
                }).forEach(function (row) { body.appendChild(row); });
            }
            th.addEventListener("click", sort);
            th.addEventListener("keydown", function (e) { if (e.key === "Enter") sort(); });
        });
    });

    document.querySelectorAll(".flash-success").forEach(function (message) {
        setTimeout(function () { message.remove(); }, 6000);
    });
})();

/* Rotating DNA helix and pointer light */
(function () {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.querySelectorAll("canvas.helix").forEach(function (c) {
        const g = c.getContext("2d");
        function draw(time) {
            const w = c.width = c.clientWidth, h = c.height = c.clientHeight;
            const amp = Math.min(h * 0.36, 130), n = Math.floor(w / 18);
            for (let i = 0; i < n; i++) {
                const a = i * 0.32 + time / 900, x = i * 18 + 9;
                const y1 = h / 2 + Math.sin(a) * amp, y2 = h / 2 - Math.sin(a) * amp;
                g.strokeStyle = "rgba(103,181,173,.22)";
                g.beginPath(); g.moveTo(x, y1); g.lineTo(x, y2); g.stroke();
                [[y1, Math.cos(a), "34,211,238"], [y2, -Math.cos(a), "129,140,248"]].forEach(function (p) {
                    g.fillStyle = "rgba(" + p[2] + "," + (0.6 + p[1] * 0.35) + ")";
                    g.beginPath(); g.arc(x, p[0], 3.5 + p[1] * 1.8, 0, 7); g.fill();
                });
            }
            if (!still) requestAnimationFrame(draw);
        }
        requestAnimationFrame(draw);
    });
    document.addEventListener("pointermove", function (e) {
        const card = e.target.closest(".panel, .card, .stat-card");
        if (!card) return;
        const box = card.getBoundingClientRect();
        card.style.setProperty("--mx", e.clientX - box.left + "px");
        card.style.setProperty("--my", e.clientY - box.top + "px");
    });
})();

/* Quick page search (Ctrl+K) and CSV export for tables */
(function () {
    const links = Array.from(document.querySelectorAll("#sidebarNavigation a"));
    if (links.length) {
        const box = document.createElement("dialog");
        box.className = "palette";
        box.innerHTML = '<input type="search" placeholder="Go to page" aria-label="Go to page"><div></div>';
        document.body.appendChild(box);
        const input = box.querySelector("input"), list = box.querySelector("div");
        function show() {
            list.replaceChildren(...links.filter(function (a) {
                return a.textContent.toLowerCase().includes(input.value.toLowerCase());
            }).map(function (a) {
                const item = document.createElement("a");
                item.href = a.href;
                item.textContent = a.textContent.trim();
                return item;
            }));
        }
        function open() { input.value = ""; show(); box.showModal(); }
        input.addEventListener("input", show);
        input.addEventListener("keydown", function (e) { if (e.key === "Enter" && list.firstChild) location.href = list.firstChild.href; });
        box.addEventListener("click", function (e) { if (e.target === box) box.close(); });
        document.addEventListener("keydown", function (e) {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && !box.open) { e.preventDefault(); open(); }
        });
        const trigger = document.createElement("button");
        trigger.type = "button";
        trigger.className = "theme-switch top-search";
        trigger.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true" style="flex:none;opacity:.65"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg><span>Search pages</span>';
        trigger.addEventListener("click", open);
        const account = document.querySelector(".user-account");
        if (account) account.before(trigger);
    }
    // Export is for staff pages only, not the patient portal.
    if (document.querySelector(".sidebar")) document.querySelectorAll(".content table").forEach(function (table) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "theme-switch export";
        button.textContent = "Export CSV";
        button.addEventListener("click", function () {
            const heads = Array.from(table.querySelectorAll("thead th"));
            const skip = heads.findIndex(function (h) { return /action/i.test(h.textContent); });
            const csv = Array.from(table.rows).filter(function (r) { return r.style.display !== "none"; }).map(function (r) {
                return Array.from(r.cells).filter(function (c, i) { return i !== skip; }).map(function (c) {
                    let v = c.textContent.trim().replace(/\s+/g, " ");
                    if (/^[=+\-@]/.test(v)) v = "'" + v;
                    return '"' + v.replace(/"/g, '""') + '"';
                }).join(",");
            }).join("\r\n");
            const a = document.createElement("a");
            a.href = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv" }));
            a.download = "medlab.csv";
            a.click();
            URL.revokeObjectURL(a.href);
        });
        (table.closest(".table-container") || table).before(button);
    });
})();

/* Scroll reveal and smooth chart curve */
(function () {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const seen = new IntersectionObserver(function (items) {
        items.forEach(function (item) {
            if (!item.isIntersecting) return;
            item.target.classList.add("shown");
            seen.unobserve(item.target);
        });
    });
    document.querySelectorAll(".md2 .panel, .content .card").forEach(function (el) { el.classList.add("reveal"); seen.observe(el); });
    const line = document.querySelector(".md2 svg.area polyline");
    if (!line) return;
    const p = Array.from(line.points);
    if (p.length < 2) return;
    let d = "M" + p[0].x + "," + p[0].y;
    for (let i = 1; i < p.length; i++) {
        const mid = (p[i - 1].x + p[i].x) / 2;
        d += " C" + mid + "," + p[i - 1].y + " " + mid + "," + p[i].y + " " + p[i].x + "," + p[i].y;
    }
    const svg = line.ownerSVGElement;
    const curve = document.createElementNS("http://www.w3.org/2000/svg", "path");
    curve.setAttribute("d", d);
    line.after(curve);
    line.style.display = "none";
    const area = svg.querySelector("polygon");
    if (area) {
        const shape = document.createElementNS("http://www.w3.org/2000/svg", "path");
        shape.setAttribute("d", d + " L" + p[p.length - 1].x + ",220 L" + p[0].x + ",220 Z");
        shape.style.cssText = "fill:url(#f);stroke:none";
        area.replaceWith(shape);
    }
    const length = curve.getTotalLength();
    curve.style.strokeDasharray = length;
    curve.animate([{ strokeDashoffset: length }, { strokeDashoffset: 0 }], { duration: 1500, easing: "ease-out" });
})();

/* Status ring: hover a slice or legend row */
document.querySelectorAll(".ringwrap").forEach(function (wrap) {
    const num = document.getElementById("ringNum"), name = document.getElementById("ringName");
    const total = wrap.querySelectorAll(".seg").length && Array.from(wrap.querySelectorAll(".seg")).reduce(function (sum, s) { return sum + Number(s.dataset.n); }, 0);
    wrap.parentElement.querySelectorAll(".seg, .legend span").forEach(function (el) {
        const seg = Array.from(wrap.querySelectorAll(".seg")).find(function (s) { return s.dataset.name === el.dataset.name; });
        if (!seg) return;
        el.addEventListener("pointerenter", function () { seg.classList.add("on"); wrap.classList.add("pick"); num.textContent = seg.dataset.n; name.textContent = seg.dataset.name; });
        el.addEventListener("pointerleave", function () { seg.classList.remove("on"); wrap.classList.remove("pick"); num.textContent = total; name.textContent = "Total samples"; });
    });
});

/* Short welcome screen, only right after signing in */
(function () {
    const form = document.getElementById("loginForm");
    try {
        if (form) {
            form.addEventListener("submit", function () { sessionStorage.setItem("medlab-welcome", "1"); });
            return;
        }
        if (document.body.dataset.page !== "home" || !sessionStorage.getItem("medlab-welcome")) return;
        sessionStorage.removeItem("medlab-welcome");
    } catch (e) { return; }
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const splash = document.createElement("div");
    splash.className = "welcome-splash";
    splash.textContent = "MEDLAB";
    document.body.appendChild(splash);
    setTimeout(function () { splash.remove(); }, 1500);
})();
