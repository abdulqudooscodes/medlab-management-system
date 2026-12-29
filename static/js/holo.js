/* Login intro: tap the heart, the body glides to the sign-in page and starts turning */
(function () {
    var holo = document.querySelector(".holo");
    if (!holo) return;
    var stage = holo.querySelector(".stage"), heart = holo.querySelector(".heart"), rotator = holo.querySelector(".rotator");
    var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    /* Download the rotation early, so it is ready when the heart is tapped */
    var ready = calm ? null : fetch(rotator.dataset.src).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.blob();
    });

    function turn(delay) {
        if (!ready) return;
        ready.then(function (blob) {
            setTimeout(function () {
                rotator.onload = function () { holo.classList.add("turning"); };
                rotator.src = URL.createObjectURL(blob);
            }, delay);
        }).catch(function () { /* the still picture stays */ });
    }

    if (!document.body.classList.contains("splash")) { turn(0); return; }

    heart.addEventListener("click", function () {
        if (!document.body.classList.contains("splash")) return;
        var from = stage.getBoundingClientRect();
        document.body.classList.remove("splash");
        var to = stage.getBoundingClientRect();
        if (!calm) stage.animate(
            [{ transform: "translate(" + (from.left - to.left) + "px," + (from.top - to.top) + "px) scale(" + from.height / to.height + ")" },
             { transform: "none" }],
            { duration: 1600, easing: "cubic-bezier(.45,0,.2,1)" });
        turn(calm ? 0 : 1500);
        setTimeout(function () { document.getElementById("username").focus({ preventScroll: true }); }, 1700);
    });
})();
