/* MEDLAB interface helpers. Display only: no data is changed or sent. */
document.addEventListener("DOMContentLoaded", function () {
    const tones = {
        "Registered": "#6c55c4", "Collected": "#a8468f", "Received at Laboratory": "#4357ad",
        "Under Testing": "#c4582c", "Testing Completed": "#137f78", "Report Ready": "#1c6f9e",
        "Delivered": "#94651a", "Rejected": "#b4232c", "Cancelled": "#66757d",
        "Pending": "#94651a", "In Progress": "#1c6f9e", "Completed": "#137f78"
    };

    // Brighter shades of the same colours for rings and bars. The darker ones above are for text.
    const fills = {
        "Registered": "#8b6cff", "Collected": "#d65db1", "Received at Laboratory": "#6366f1",
        "Under Testing": "#fb923c", "Testing Completed": "#19d3cf", "Report Ready": "#2f80ff",
        "Delivered": "#22c55e", "Rejected": "#f43f5e", "Cancelled": "#94a3b8",
        "Pending": "#fbbf24", "In Progress": "#2f80ff", "Completed": "#14b8a6"
    };

    // Database timestamps such as 2026-12-24 11:15:16.892584 become 24 Dec 2026, 11:15
    const stamp = /^(\d{4})-(\d\d)-(\d\d)[ T](\d\d):(\d\d)(:[\d.]+)?([+-][\d:]+)?$/;
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    document.querySelectorAll(".content td").forEach(function (cell) {
        if (cell.children.length) return;
        const m = cell.textContent.trim().match(stamp);
        if (m) cell.textContent = Number(m[3]) + " " + months[m[2] - 1] + " " + m[1] + ", " + m[4] + ":" + m[5];
    });

    // Colour status labels wherever they appear
    document.querySelectorAll(".content .test-status, .content .status-badge, .content td").forEach(function (el) {
        const text = el.textContent.trim();
        if (el.children.length || !tones[text]) return;
        let badge = el;
        if (el.tagName === "TD") {
            badge = document.createElement("span");
            badge.textContent = text;
            el.textContent = "";
            el.appendChild(badge);
        }
        badge.classList.add("tone");
        badge.style.setProperty("--tone", tones[text]);
    });

    // Top bar: date and user initial
    const account = document.querySelector(".user-account");
    if (account) {
        const date = document.createElement("span");
        date.className = "top-date";
        date.textContent = new Date().toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
        account.before(date);
        const bell = document.querySelector(".topbar .bell");
        if (bell) date.after(bell);
        const name = account.querySelector(".user-name");
        const avatar = document.createElement("span");
        avatar.className = "user-avatar";
        avatar.textContent = name ? name.textContent.trim().charAt(0).toUpperCase() : "M";
        account.prepend(avatar);
    }

    // Switch wide tables to a card layout instead of letting columns get cut off
    function fitTables() {
        document.querySelectorAll(".content table").forEach(function (table) {
            const labels = Array.from(table.querySelectorAll("thead th"), function (th) { return th.textContent.trim(); });
            table.querySelectorAll("tbody tr").forEach(function (row) {
                Array.from(row.cells).forEach(function (cell, i) {
                    if (cell.colSpan === 1) cell.dataset.label = labels[i] || "";
                });
            });
            table.classList.remove("stacked");
            if (table.scrollWidth > table.parentElement.clientWidth + 1) table.classList.add("stacked");
        });
    }
    requestAnimationFrame(fitTables);
    window.addEventListener("resize", fitTables);
    window.addEventListener("load", fitTables);

    // Status summary chart, counted from the rows shown on the page
    const headings = {
        sample_tracking: "Samples by current status",
        sample_management: "Samples by current status",
        test_processing: "Assigned tests by status",
        test_assignments: "Assigned tests by status"
    };
    const title = headings[document.body.dataset.page];
    if (!title) return;

    const counts = {};
    let total = 0;
    document.querySelectorAll(".content tbody tr").forEach(function (row) {
        for (const cell of row.cells) {
            if (cell.querySelector("select")) continue;
            const text = cell.textContent.trim();
            if (tones[text]) {
                counts[text] = (counts[text] || 0) + 1;
                total++;
                break;
            }
        }
    });
    if (!total) return;

    function make(tag, className, text) {
        const el = document.createElement(tag);
        if (className) el.className = className;
        if (text !== undefined) el.textContent = text;
        return el;
    }
    const panel = make("section", "insight");
    const ring = make("div", "ring");
    const centre = make("div");
    centre.append(make("b", "", total), make("small", "", "Total"));
    ring.appendChild(centre);
    const body = make("div");
    const stack = make("div", "stack");
    const keys = make("div", "keys");
    let start = 0;
    const slices = [];
    Object.keys(tones).filter(function (k) { return counts[k]; }).forEach(function (k) {
        const share = counts[k] / total * 100;
        slices.push(fills[k] + " " + start + "% " + (start + share) + "%");
        start += share;
        const part = make("i");
        part.style.cssText = "width:" + share + "%;background:" + fills[k];
        stack.appendChild(part);
        const key = make("span");
        const dot = make("i");
        dot.style.background = fills[k];
        key.append(dot, document.createTextNode(k + ": " + counts[k]));
        keys.appendChild(key);
    });
    ring.style.background = "conic-gradient(" + slices.join(",") + ")";
    body.append(make("h3", "", title), stack, keys);
    panel.append(ring, body);
    const welcome = document.querySelector(".content .welcome");
    if (welcome) welcome.after(panel);
});

/* MEDLAB motion and chart tooltips (display only) */
document.addEventListener("DOMContentLoaded", function () {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // Count numbers up to their real value
    document.querySelectorAll(".md2 [data-n], .stat-card strong, .stat-card h2, .donut b").forEach(function (el) {
        const text = el.textContent.trim();
        if (still || el.children.length || !/^\d+$/.test(text)) return;
        const end = Number(text);
        let start;
        requestAnimationFrame(function step(now) {
            start = start || now;
            const p = Math.min((now - start) / 900, 1);
            el.textContent = Math.round(end * (1 - Math.pow(1 - p, 3)));
            if (p < 1) requestAnimationFrame(step);
        });
    });

    // Draw the monthly activity line
    const line = document.querySelector("svg.area polyline");
    if (line && !still && line.animate) {
        const length = line.getTotalLength();
        line.style.strokeDasharray = length;
        line.animate([{ strokeDashoffset: length }, { strokeDashoffset: 0 }], { duration: 1300, easing: "ease-out" });
    }

    // Tooltips on chart points
    const tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.hidden = true;
    document.body.appendChild(tip);
    document.querySelectorAll("svg.area circle").forEach(function (dot) {
        const title = dot.querySelector("title");
        if (!title) return;
        const label = title.textContent;
        title.remove();
        dot.setAttribute("aria-label", label);
        dot.addEventListener("pointerenter", function () {
            const box = dot.getBoundingClientRect();
            tip.textContent = label + " samples";
            tip.style.left = box.left + box.width / 2 + "px";
            tip.style.top = box.top + "px";
            tip.hidden = false;
        });
        dot.addEventListener("pointerleave", function () { tip.hidden = true; });
    });
});
