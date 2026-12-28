/* Click sounds (made in the browser, no audio files), sound on/off button, soft entrance */
(function () {
  var ctx, on = true;
  try { on = localStorage.getItem("medlab-sound") !== "off"; } catch (e) {}
  function tone(f, t, len) {
    var o = ctx.createOscillator(), g = ctx.createGain(), s = ctx.currentTime + t;
    o.frequency.setValueAtTime(f, s); g.gain.setValueAtTime(0.07, s); g.gain.exponentialRampToValueAtTime(0.001, s + len);
    o.connect(g); g.connect(ctx.destination); o.start(s); o.stop(s + len);
  }
  function play(organ) {
    if (!on) return;
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)(); ctx.resume();
      if (organ) { tone(110, 0, 0.12); tone(85, 0.16, 0.14); tone(880, 0, 0.06); } else tone(660, 0, 0.07);
    } catch (e) {}
  }
  document.addEventListener("click", function (e) {
    var t = e.target.closest("a,button,summary");
    if (t && t.id !== "fx-sound") play(!!t.closest(".og-tiles"));
  }, true);
  var b = document.createElement("button");
  b.id = "fx-sound"; b.type = "button";
  b.style.cssText = "position:fixed;left:14px;bottom:14px;z-index:70;width:44px;height:44px;min-height:0;margin:0;padding:0;border:0;border-radius:50%;background:#206165;color:#fff;font-size:20px;cursor:pointer;box-shadow:0 8px 20px #0004";
  function label() { b.textContent = on ? "🔊" : "🔇"; b.setAttribute("aria-label", on ? "Turn sound off" : "Turn sound on"); }
  b.onclick = function () { on = !on; label(); try { localStorage.setItem("medlab-sound", on ? "on" : "off"); } catch (e) {} play(false); };
  label(); const bar = document.querySelector(".topbar .user-account");
  if (bar) { bar.before(b); b.classList.add("in-bar"); } else document.body.appendChild(b);
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches && Element.prototype.animate)
    document.querySelectorAll(".gcard,.neo .nc,.pv .card").forEach(function (c, i) {
      c.animate([{ opacity: 0, transform: "translateY(24px)" }, { opacity: 1, transform: "none" }], { duration: 600, delay: Math.min(i * 60, 700), easing: "cubic-bezier(.2,.7,.2,1)", fill: "backwards" });
    });
})();
