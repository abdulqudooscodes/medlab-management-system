/* Medical line icons for tests and specimens (display only) */
document.addEventListener("DOMContentLoaded", function () {
    const rules = [
        [/liver|lft|sgpt|sgot|bilirubin|hepat/i, "#9a4b32", '<path d="M3 10c0-3 3-5 8-5 5 0 10 1 10 4 0 4-5 4-8 6-2 1.5-3 4-6 4-2.5 0-4-4-4-9zM13 5.2V13"/>'],
        [/kidney|rft|renal|creatinine|urea\b/i, "#8b3f5c", '<path d="M13 3c4 0 7 4 7 9s-3 9-7 9c-3 0-4-2-3-4s2-3 2-5-3-2-3-5 1-4 4-4zM10 13c-3 0-4 3-4 8"/>'],
        [/lipid|cholest|cardiac|troponin|heart/i, "#b4232c", '<path d="M12 21C5 16 3 12 3 8.5A4.5 4.5 0 0112 6a4.5 4.5 0 019 2.5c0 3.5-2 7.5-9 12.5zM6 12h3l2-3 2 6 2-3h3"/>'],
        [/sugar|glucose|bsf|bsr|hba1c|diabet/i, "#a86212", '<rect x="6" y="3" width="12" height="18" rx="3"/><path d="M9 7h6v4H9zM12 15v.01"/>'],
        [/urine|urin|ure\b/i, "#8a7200", '<path d="M6 7h12l-1.5 14h-9zM5 3h14v4H5zM7 13h10"/>'],
        [/dna|pcr|genetic/i, "#1f6064", '<path d="M7 3c0 6 10 12 10 18M17 3C17 9 7 15 7 21M8 6h8M8 18h8M10 9.5h4M10 14.5h4"/>'],
        [/thyroid|tsh|\bt3\b|\bt4\b/i, "#296e70", '<path d="M12 9v7M12 12c-2-6-8-8-8-1 0 8 6 10 8 3 2 7 8 5 8-3 0-7-6-5-8 1z"/>'],
        [/culture|bacteri|viral|microb|covid|dengue|malaria/i, "#3f6b2a", '<circle cx="12" cy="12" r="5"/><path d="M12 7V3M12 17v4M7 12H3M17 12h4M8.5 8.5L6 6M15.5 15.5L18 18M15.5 8.5L18 6M8.5 15.5L6 18"/>'],
        [/swab/i, "#286e70", '<path d="M4 20L16 8"/><ellipse cx="17.5" cy="6.5" rx="2" ry="3.5" transform="rotate(45 17.5 6.5)"/>'],
        [/blood|cbc|h[ae]moglobin|platelet|esr/i, "#b4232c", '<path d="M12 3s7 8 7 12a7 7 0 01-14 0c0-4 7-12 7-12zM9 15a3 3 0 003 3"/>']
    ];
    const flask = [/./, "#1e5056", '<path d="M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3M7 15h10"/>'];
    function icon(name) {
        const r = rules.find(function (x) { return x[0].test(name); }) || flask;
        const s = document.createElement("span");
        s.className = "med-ico";
        s.style.color = r[1];
        s.setAttribute("aria-hidden", "true");
        s.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + r[2] + "</svg>";
        // A real photo replaces the line icon when its file exists
        const keys = ["liver", "kidney", "heart", "glucose", "urine", "dna", "thyroid", "culture", "swab", "blood"];
        const photo = new Image();
        photo.alt = "";
        photo.onload = function () { s.replaceChildren(photo); };
        const key = keys[rules.indexOf(r)] || "lab";
        // Ask only for photos that are really there, so there are no 404 errors.
        const organs = { liver: "liver", kidney: "kidneys", heart: "heart", glucose: "sugar", urine: "urine", thyroid: "thyroid", blood: "blood" };
        if ((document.body.dataset.photos || "").split(" ").includes(key)) photo.src = "/static/images/tests/" + key + ".jpg";
        else if (organs[key]) photo.src = "/static/images/organ_" + organs[key] + ".webp";
        return s;
    }
    document.querySelectorAll("[data-med]").forEach(function (el) { el.prepend(icon(el.dataset.med)); });
    document.querySelectorAll(".content table").forEach(function (table) {
        const heads = Array.from(table.querySelectorAll("thead th"), function (th) { return th.textContent; });
        table.querySelectorAll("tbody tr").forEach(function (row) {
            Array.from(row.cells).forEach(function (cell, i) {
                if (cell.colSpan > 1 || !/specimen|test( name|$)/i.test((heads[i] || "").trim()) || cell.querySelector("select,input,button,form")) return;
                cell.prepend(icon(cell.textContent));
            });
        });
    });
});
