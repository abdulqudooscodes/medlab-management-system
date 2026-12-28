"""Settings > Dashboard and animations. One choice for the whole lab, admin only."""
import json
import re

from flask import abort, flash, g, redirect, render_template, request, url_for
from markupsafe import Markup

from db import get_db_connection

# key: (name on the settings page, kind). kind decides which choices are offered.
CARDS = {
    "kpis": ("Title and totals", "plain"),
    "buttons": ("Register / New sample buttons", "plain"),
    "picture": ("Body picture", "picture"),
    "monthly": ("Monthly work", "top"),
    "calendar": ("Calendar", "top"),
    "progress": ("Lab progress", "grid"),
    "daily": ("Samples, last 30 days", "grid"),
    "recent": ("Recent samples", "top"),
    "hours": ("Busy hours", "grid"),
    "turnaround": ("Turnaround time", "grid"),
    "journey": ("Sample journey", "grid"),
    "tests": ("Most requested tests", "grid"),
    "specimens": ("Specimens", "donut"),
    "weekdays": ("Busy weekdays", "grid"),
    "ages": ("Patients by age", "grid"),
    "gender": ("Patients by gender", "donut"),
    "value_test": ("Test value by test", "grid"),
    "value_month": ("Test value by month", "grid"),
}
SIZES = {
    "grid": {"": "Default", "2": "Small (one third)", "3": "Medium (half)", "6": "Full width"},
    "donut": {"": "Default", "2": "Small (one third)", "3": "Medium (half)", "6": "Full width"},
    "top": {"": "Default", "small": "Small", "large": "Large"},
    "picture": {"": "Default", "small": "Small", "large": "Large"},
}
ANIMATIONS = {
    "page": ("Page opening", "smooth fade off"),
    "enter": ("Cards appear", "none fade up down left right zoom flip bounce blur"),
    "stagger": ("Cards appear", "together one-by-one"),
    "speed": ("Speed", "normal slow fast"),
    "hover": ("Mouse over a card", "none lift grow glow tilt border"),
    "charts": ("Charts", "none grow fade wipe pop"),
    "buttons": ("Buttons", "none press grow pulse shine bounce"),
    "rows": ("Table rows", "none fade slide highlight"),
    "icons": ("Icons on mouse over", "none bounce spin swing"),
    "menu": ("Side menu on mouse over", "none slide grow"),
    "picture": ("Body picture parts", "float still pulse glow"),
}
ANIMATION_LABELS = {"stagger": "Order", "enter": "Cards appear"}
COLOURS = ("bg", "text", "chart")
# Cards whose height the admin can type in pixels.
SIZED = ("monthly", "progress", "daily", "recent", "hours", "turnaround", "journey", "tests",
         "specimens", "weekdays", "ages", "gender", "value_test", "value_month")
LOW, HIGH = 200, 600

# Movement that keeps playing on a chart.
MOVING = tuple(k for k in SIZED if k != "recent")
LIVE = {"none": "Off", "soft": "On"}
PACE = {"slow": ("Slow", 1.5), "normal": ("Normal", 1), "fast": ("Fast", .7)}
FRAMES = (
    "@keyframes lv-sheen{55%,100%{translate:100% 0}}"
    "@keyframes lv-light{12%{filter:brightness(1.18)}24%{filter:none}}"
    "@keyframes lv-ping{0%{stroke-width:2.5;stroke-opacity:1}"
    "70%{stroke-width:11;stroke-opacity:.15}100%{stroke-width:2.5;stroke-opacity:1}}"
)


def moving(card, pace):
    """A quiet live effect: nothing changes shape or place, only a soft light passes."""
    rules = []

    def add(parts, body):
        rules.append(",".join(f"{card} {p}" for p in parts) + "{" + body + "}")

    def run(parts, name, seconds):
        add(parts, f"animation:{name} {seconds * pace:.2f}s ease-in-out infinite!important")

    # A sheen that slides along the progress bars; their colours stay as they are.
    add([".meter-row i", ".bars i"], "position:relative;overflow:hidden")
    add([".meter-row i::after", ".bars i::after"],
        "content:'';position:absolute;inset:0;translate:-100% 0;background:"
        "linear-gradient(90deg,transparent,rgba(255,255,255,.4),transparent)")
    run([".meter-row i::after", ".bars i::after"], "lv-sheen", 4)
    # Columns, pie parts and rings brighten a little, one after another.
    run(['rect[rx="3"]', ".slice", "circle[stroke-dasharray]"], "lv-light", 5)
    for n in range(1, 32):
        add([f'rect[rx="3"]:nth-of-type({n})', f".slice:nth-of-type({n})"],
            f"animation-delay:{(n - 1) * .08 * pace:.2f}s!important")
    # Only the newest point of a line chart gets a gentle "live" ring.
    run(["circle.dot:last-of-type", "#main circle:last-of-type"], "lv-ping", 2.4)
    return "@media(prefers-reduced-motion:no-preference){" + "".join(rules) + "}"


# Cards with a height of their own: the "all charts" number does not change them.
OWN = {"picture": (400, 800), "calendar": (250, 600)}


def limits(key):
    return OWN.get(key, (LOW, HIGH))


def pixels(value, low=LOW, high=HIGH):
    """A whole number from low to high, or None."""
    text = str(value or "").strip()
    return int(text) if text.isdecimal() and low <= int(text) <= high else None
HEX = re.compile(r"#[0-9a-fA-F]{6}")


def load():
    try:
        with get_db_connection() as connection:
            row = connection.execute("SELECT data FROM ui_config WHERE id = 1").fetchone()
        return json.loads(row[0]) if row else {}
    except Exception:
        return {}


def clean(form):
    """Keep only choices that are on the lists."""
    cards, motion = {}, {}
    for key, (_, kind) in CARDS.items():
        choice = {}
        if not form.get(f"show_{key}"):
            choice["hide"] = True
        size = form.get(f"size_{key}", "")
        if size and size in SIZES.get(kind, {}):
            choice["size"] = size
        for name in COLOURS:
            value = form.get(f"{name}_{key}", "")
            if form.get(f"use_{name}_{key}") and HEX.fullmatch(value):
                choice[name] = value
        height = pixels(form.get(f"height_{key}"), *limits(key))
        if height and (key in SIZED or key in OWN):
            choice["height"] = height
        if key in MOVING and form.get(f"live_{key}", "") in LIVE:
            choice["live"] = form.get(f"live_{key}")
        if choice:
            cards[key] = choice
    for key, (_, options) in ANIMATIONS.items():
        value = form.get(f"anim_{key}", "")
        if value in options.split():
            motion[key] = value
    data = {"cards": cards, "motion": motion}
    if pixels(form.get("height_all")):
        data["height"] = pixels(form.get("height_all"))
    if form.get("live_all", "") in LIVE:
        data["live"] = form.get("live_all")
    if form.get("live_speed", "") in PACE:
        data["speed"] = form.get("live_speed")
    return data


def readable(background):
    """Dark or white text, whichever can be read on this background."""
    r, g_, b = (int(background[i:i + 2], 16) for i in (1, 3, 5))
    return "#0d1a1f" if 0.299 * r + 0.587 * g_ + 0.114 * b > 150 else "#ffffff"


def css(config):
    """Style rules for the chosen cards. Every value was checked by clean()."""
    rules = []
    base = "html body.app.app.app.app.app.app.page-dashboard .content .lab "
    every = pixels(config.get("height"))
    cards = dict(config.get("cards", {}))
    if every:
        for key in SIZED:
            cards.setdefault(key, {})
    if config.get("live") in LIVE:
        for key in MOVING:
            cards.setdefault(key, {})
    pace = PACE.get(config.get("speed"), PACE["normal"])[1]
    for key, choice in cards.items():
        if key not in CARDS:
            continue
        kind = CARDS[key][1]
        card = f'{base}[data-card="{key}"][data-card="{key}"]'

        def add(parts, body):
            rules.append(",".join(f"{card} {p}".rstrip() for p in parts) + "{" + body + "}")

        if choice.get("hide"):
            add([""], "display:none!important")
            continue
        size = choice.get("size")
        if size and size in SIZES.get(kind, {}):
            if kind in ("grid", "donut"):
                rules.append(f"@media(min-width:1101px){{{card}{{grid-column:span {int(size)}!important}}}}")
            elif kind == "top":
                add([""], f"zoom:{'.85' if size == 'small' else '1.15'}")
            else:
                height, width = ("540px", "115%") if size == "small" else ("690px", "150%")
                rules.append(f"@media(min-width:1001px){{{card}{{min-height:{height}!important}}"
                             f"{card} .fig{{width:{width}!important}}}}")
        height = (pixels(choice.get("height")) or every) if key in SIZED else None
        if height:
            add([""], f"--sized:1;height:{height}px!important;min-height:0!important;"
                      "max-height:none!important;box-sizing:border-box;display:flex!important;"
                      "flex-direction:column;align-self:start!important;width:100%;overflow:auto")
            add(["> *"], "flex:none")
            add(["[data-chart]", ".scroll", "#main"],
                "flex:1 1 0!important;min-height:0!important;height:auto!important;"
                "max-height:none!important;overflow:auto")
            add(["[data-chart] > svg"], "height:100%!important;max-height:100%!important;"
                                        "margin-top:0!important")
            add([".bars i"], f"height:calc(var(--h) * {(height - 130) / 100}px)!important")
        own = pixels(choice.get("height"), *limits(key)) if key in OWN else None
        if own and key == "picture":
            # The picture is 4:3, so its width follows the height, up to the column's width.
            rules.append(f"@media(min-width:1001px){{{card}{{height:{own}px!important;"
                         f"min-height:0!important}}{card} .fig{{width:min({own * 4 // 3}px,150%)!important}}}}")
        elif own:
            add([""], f"height:{own}px!important;min-height:0!important;box-sizing:border-box;"
                      "display:flex!important;flex-direction:column;align-self:start!important;"
                      "width:100%;overflow:auto")
            add(["> *"], "flex:none")
            add([".cal"], "flex:1 1 0!important;grid-auto-rows:1fr;align-items:center")
            add([".cal > *"], "padding-top:0!important;padding-bottom:0!important;line-height:1.3!important")
            add([".cal .today"], f"width:{min(30, (own - 110) // 6)}px!important;"
                                 f"height:{min(30, (own - 110) // 6)}px!important")
        live = choice.get("live") or config.get("live")
        if key in MOVING and live == "soft":
            rules.append(moving(card, pace))
        bg, text, chart = (choice.get(n) for n in COLOURS)
        bg, text, chart = (v if v and HEX.fullmatch(v) else None for v in (bg, text, chart))
        if bg:
            add([""], f"background:{bg}!important")
            text = text or readable(bg)
        if text:
            add(["", "h1", "h2", "small", "p", "span", "strong", "dt", "td", "th", "i", "b"],
                f"color:{text}!important")
            add(["svg text"], f"fill:{text}!important")
        if chart:
            add(["rect"], f"fill:{chart}!important")
            add([".meter-row i", ".bars i", ".cal .today"], f"background:{chart}!important")
            add(['circle[style*="url(#neo)"]', 'circle[stroke="url(#neo)"]', 'path[stroke="url(#neo)"]',
                 ".dot", "#main circle", '#main path[stroke="#307a7a"]'], f"stroke:{chart}!important")
            add(['path[fill="url(#fade)"]', '#main path[fill="#307a7a1a"]'],
                f"fill:{chart}!important;fill-opacity:.18")
    return "\n".join([FRAMES, *rules])


def add_appearance_routes(app):
    @app.context_processor
    def look():
        def ui():
            config = load()
            motion = config.get("motion", {})
            attrs = Markup(" ").join(
                Markup('data-a-{}="{}"').format(k, v) for k, v in motion.items() if k in ANIMATIONS)
            return {"css": Markup(css(config)), "attrs": attrs}
        return {"ui": ui}

    @app.route("/settings/appearance", methods=["GET", "POST"])
    def appearance():
        if not g.current_user or g.current_user["role"] != "admin":
            abort(403)
        if request.method == "POST":
            data = {} if request.form.get("reset") else clean(request.form)
            with get_db_connection() as connection:
                connection.execute(
                    "INSERT INTO ui_config VALUES (1, %s) ON CONFLICT (id) "
                    "DO UPDATE SET data = EXCLUDED.data", (json.dumps(data),))
            flash("Default look restored." if request.form.get("reset") else "Look saved.", "success")
            return redirect(url_for("appearance"))
        config = load()
        return render_template("appearance.html", cards=CARDS, sizes=SIZES,
                               animations=ANIMATIONS, labels=ANIMATION_LABELS,
                               chosen=config.get("cards", {}), sized=SIZED, own=OWN, low=LOW, high=HIGH,
                               every=config.get("height", ""), moving=MOVING, live=LIVE, pace=PACE,
                               live_all=config.get("live", ""), speed=config.get("speed", "normal"), motion=config.get("motion", {}))
