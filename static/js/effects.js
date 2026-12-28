/* Small effects: counting numbers, click ripple, circular theme change, menu names, success toast */
(function () {
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const style = document.createElement("style");
    style.textContent =
        ".fx-ring{position:fixed;width:36px;height:36px;margin:-18px 0 0 -18px;border:2px solid #61b2aa;border-radius:50%;pointer-events:none;z-index:9998}" +
        ".fx-tip{position:fixed;translate:0 -50%;padding:5px 11px;border-radius:8px;background:#112b34;color:#fff;font:600 12px system-ui,sans-serif;pointer-events:none;z-index:9999}" +
        ".flash-success{position:fixed!important;left:50%;bottom:24px;translate:-50% 0;width:max-content;max-width:90vw;z-index:9997;box-shadow:0 14px 34px #08182040}" +
        "::view-transition-old(root),::view-transition-new(root){animation:none;mix-blend-mode:normal}";
    document.head.appendChild(style);

    /* Menu names beside icon-only sidebar links */
    let tip;
    function hide() { if (tip) tip.remove(); tip = null; }
    document.querySelectorAll("#sidebarNavigation a").forEach(function (link) {
        link.addEventListener("pointerenter", function () {
            hide();
            const box = link.getBoundingClientRect(), name = link.textContent.trim();
            if (box.width > 90 || !name || innerWidth < 900) return;
            tip = document.createElement("span");
            tip.className = "fx-tip";
            tip.textContent = name;
            tip.style.left = box.right + 10 + "px";
            tip.style.top = box.top + box.height / 2 + "px";
            document.body.appendChild(tip);
        });
        link.addEventListener("pointerleave", hide);
    });
    /* Soft tick on every button or link press */
    let audio;
    document.addEventListener("pointerdown", function (e) {
        const Audio = window.AudioContext || window.webkitAudioContext;
        if (!Audio || e.button !== 0 || !e.target.closest("a, button, .bs-spot")) return;
        audio = audio || new Audio();
        audio.resume();
        const tone = audio.createOscillator(), volume = audio.createGain(), now = audio.currentTime;
        tone.frequency.setValueAtTime(1500, now);
        tone.frequency.exponentialRampToValueAtTime(600, now + .05);
        volume.gain.setValueAtTime(.12, now);
        volume.gain.exponentialRampToValueAtTime(.001, now + .06);
        tone.connect(volume).connect(audio.destination);
        tone.start(now);
        tone.stop(now + .07);
    });
    if (calm) return;

    /* Dashboard numbers count up */
    document.querySelectorAll(".kpi strong, .stat-card strong, .stat-card h3").forEach(function (el) {
        const text = el.textContent.trim();
        if (!/^\d+$/.test(text)) return;
        const end = Number(text);
        let start;
        requestAnimationFrame(function step(now) {
            start = start || now;
            const t = Math.min((now - start) / 1100, 1);
            el.textContent = Math.round(end * (1 - Math.pow(1 - t, 3)));
            if (t < 1) requestAnimationFrame(step);
        });
    });

    /* Ring where the user clicks */
    document.addEventListener("click", function (e) {
        if (!e.clientX || !e.target.closest("a, button")) return;
        const ring = document.createElement("span");
        ring.className = "fx-ring";
        ring.style.left = e.clientX + "px";
        ring.style.top = e.clientY + "px";
        document.body.appendChild(ring);
        ring.animate([{ scale: .3, opacity: 1 }, { scale: 1.6, opacity: 0 }], 450).onfinish = function () { ring.remove(); };
    });

    /* New theme spreads out as a circle from the theme button */
    let passing = false;
    document.addEventListener("click", function (e) {
        const button = e.target.closest(".theme-switch:not(.top-search):not(.export)");
        if (passing || !button || !document.startViewTransition) return;
        e.stopImmediatePropagation();
        const box = button.getBoundingClientRect();
        const x = box.left + box.width / 2, y = box.top + box.height / 2;
        const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
        document.startViewTransition(function () {
            passing = true;
            button.click();
            passing = false;
        }).ready.then(function () {
            document.documentElement.animate(
                { clipPath: ["circle(0 at " + x + "px " + y + "px)", "circle(" + r + "px at " + x + "px " + y + "px)"] },
                { duration: 650, easing: "ease-in-out", pseudoElement: "::view-transition-new(root)" });
        });
    }, true);
})();
