/* Login intro: a beating heart opens the sign-in form, then the body zooms gently inside two turning rings */
(function () {
    var stage = document.querySelector(".holo .stage");
    if (!stage) return;
    var heart = stage.querySelector(".heart");
    var canvas = stage.querySelector("canvas"), c = canvas.getContext("2d");
    var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    /* points are percentages of the picture */
    var flows = [{ paths: [[[51.6,25.6],[51.0,20.4],[47.1,17.4],[46.8,10.7]],[[51.0,20.4],[54.9,17.1],[53.4,10.7]],[[51.8,21.5],[47.1,19.3],[38.5,19.3],[30.7,23.7],[25.3,32.3],[18.3,39.7],[12.0,49.4]],[[51.8,21.5],[56.5,18.5],[62.7,19.7],[69.0,23.4],[73.6,31.5],[81.4,39.7],[86.9,49.0]],[[51.0,30.1],[50.5,43.4],[44.0,47.2],[38.5,53.8],[38.5,59.0],[40.1,65.0],[37.4,73.2],[34.6,81.3],[36.2,88.0]],[[50.5,43.4],[55.7,47.2],[60.8,53.1],[59.6,62.8],[61.5,68.7],[64.0,76.1],[65.1,82.8],[63.5,89.5]]], color: "#ff6a5c" }, { paths: [[[41.2,83.6],[44.3,73.2],[43.7,59.0],[41.2,50.9],[47.4,44.9],[47.6,30.8],[51.0,27.1]],[[58.3,83.6],[56.2,73.2],[56.5,59.0],[58.8,50.9],[51.8,44.9],[47.6,37.5],[51.0,27.1]],[[15.9,43.4],[21.4,30.4],[26.8,25.6],[34.6,20.4],[45.6,20.0],[50.2,25.6]],[[83.0,43.4],[78.3,30.4],[72.1,25.6],[65.1,20.4],[53.4,20.0],[51.0,25.6]]], color: "#6cb8af" }];
    
    function splash() { return document.body.classList.contains("splash"); }

    heart.addEventListener("click", function () {
        if (!splash()) return;
        document.body.classList.remove("splash");
        setTimeout(function () { document.getElementById("username").focus(); }, 1300);
    });

    function flow(t) {
        var w = canvas.clientWidth, h = canvas.clientHeight, r = window.devicePixelRatio || 1;
        if (canvas.width !== Math.round(w * r)) { canvas.width = Math.round(w * r); canvas.height = Math.round(h * r); }
        c.setTransform(r, 0, 0, r, 0, 0);
        c.clearRect(0, 0, w, h);
        flows.forEach(function (f) {
            c.fillStyle = "#fff"; c.shadowColor = f.color; c.shadowBlur = 10;
            f.paths.forEach(function (path) {
                for (var k = 0; k < 3; k++) {
                    var p = (t / 3200 + k / 3) % 1, n = (path.length - 1) * p;
                    var i = Math.floor(n), m = n - i, a = path[i], b = path[i + 1];
                    c.globalAlpha = Math.sin(p * Math.PI);
                    c.beginPath();
                    c.arc((a[0] + (b[0] - a[0]) * m) * w / 100, (a[1] + (b[1] - a[1]) * m) * h / 100, h / 260, 0, 7);
                    c.fill();
                }
            });
        });
    }

    function frame(t) {
        if (!calm) flow(t);
        requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
})();

/* Heart flies smoothly from the chest to its new place */
(function () {
    var heart = document.querySelector(".holo .heart");
    if (!heart) return;
    heart.addEventListener("click", function () {
        if (!document.body.classList.contains("splash")) return;
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        var a = heart.getBoundingClientRect();
        /* a copy of the body stays where it was and fades away, so it does not jump */
        var body = document.querySelector(".holo .stage > img");
        var r = body.getBoundingClientRect(), copy = body.cloneNode();
        copy.alt = "";
        copy.style.cssText = "position:fixed;z-index:1;pointer-events:none;left:" + r.left + "px;top:" + r.top + "px;width:" + r.width + "px;height:" + r.height + "px";
        document.body.appendChild(copy);
        copy.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 1500, easing: "ease-in-out", fill: "forwards" }).onfinish = function () { copy.remove(); };
        requestAnimationFrame(function () {
            var b = heart.getBoundingClientRect();
            var x = a.left + a.width / 2 - b.left - b.width / 2;
            var y = a.top + a.height / 2 - b.top - b.height / 2;
            heart.animate(
                [{ translate: x + "px " + y + "px", scale: a.width / b.width }, { translate: "0px 0px", scale: 1 }],
                { duration: 2400, easing: "cubic-bezier(.45,0,.25,1)" }
            );
        });
    }, true);
})();