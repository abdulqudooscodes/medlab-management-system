"""Lab opening hours, holidays, doctor and test timings."""
from datetime import date, time

from flask import redirect, render_template, request, url_for

from db import get_db_connection
from names import MESSAGE as ENGLISH_ONLY, clean_name, is_english_name
from people import read_photo, save_photo

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def read_range(start, end, required=False):
    a, b = request.form.get(start, ""), request.form.get(end, "")
    if not a and not b and not required:
        return None, None
    try:
        a, b = time.fromisoformat(a), time.fromisoformat(b)
    except ValueError:
        raise ValueError("Enter both a start and an end time.")
    if a >= b:
        raise ValueError("The end time must be after the start time.")
    return a, b


def check_visit(connection, visit, test_ids, doctor_id):
    """Reject a booking outside lab, test or doctor timings."""
    day, at = visit.weekday(), visit.time()
    holiday = connection.execute(
        "SELECT reason FROM closed_dates WHERE day = %s", (visit.date(),)).fetchone()
    if holiday:
        raise ValueError(f"The lab is closed on this date. {holiday[0] or ''}")
    hours = connection.execute(
        "SELECT opens, closes FROM lab_hours WHERE weekday = %s", (day,)).fetchone()
    if not hours or not hours[0] or not hours[0] <= at < hours[1]:
        raise ValueError(f"The lab is not open at that time on {DAYS[day]}.")
    for name, start, end in connection.execute(
            "SELECT test_name, from_time, to_time FROM tests WHERE test_id = ANY(%s)",
            (test_ids,)).fetchall():
        if start and not start <= at <= end:
            raise ValueError(f"{name} is only done from {start:%I:%M %p} to {end:%I:%M %p}.")
    if doctor_id and not connection.execute(
            "SELECT 1 FROM doctors WHERE doctor_id = %s AND is_active "
            "AND %s = ANY(weekdays) AND starts <= %s AND ends > %s",
            (doctor_id, day, at, at)).fetchone():
        raise ValueError("This doctor is not available at that time.")


def timing_data(connection):
    def rows(sql):
        return connection.execute(sql).fetchall()
    return dict(
        days=DAYS,
        per_hour=rows("SELECT per_hour FROM lab_settings WHERE id = 1")[0][0],
        hours=rows("SELECT weekday, opens, closes FROM lab_hours ORDER BY weekday"),
        holidays=rows("SELECT day, reason FROM closed_dates "
                      "WHERE day >= CURRENT_DATE ORDER BY day"),
        doctors=rows("SELECT doctor_id, name, specialty, weekdays, starts, ends "
                     "FROM doctors WHERE is_active ORDER BY name"),
        timings=rows("SELECT test_id, test_name, from_time, to_time, report_hours, "
                     "preparation FROM tests WHERE is_active ORDER BY test_name"))


def add_timing_routes(app, save):
    @app.route("/lab-timings", methods=["GET", "POST"])
    def lab_timings():
        def update(connection):
            form, action = request.form, request.form.get("action")
            if action == "limit":
                limit = form.get("per_hour", type=int)
                if limit is None or not 0 <= limit <= 500:
                    raise ValueError("Enter a limit from 0 to 500.")
                connection.execute("UPDATE lab_settings SET per_hour=%s WHERE id=1", (limit,))
            elif action == "hours":
                for d in range(7):
                    opens, closes = read_range(f"opens{d}", f"closes{d}")
                    connection.execute(
                        "UPDATE lab_hours SET opens=%s, closes=%s WHERE weekday=%s",
                        (opens, closes, d))
            elif action == "holiday":
                try:
                    day = date.fromisoformat(form.get("day", ""))
                except ValueError:
                    raise ValueError("Choose a date.")
                connection.execute(
                    "INSERT INTO closed_dates VALUES (%s,%s) ON CONFLICT (day) "
                    "DO UPDATE SET reason = EXCLUDED.reason",
                    (day, form.get("reason", "")[:100]))
            elif action == "unholiday":
                try:
                    day = date.fromisoformat(form.get("day", ""))
                except ValueError:
                    raise ValueError("Choose a date.")
                connection.execute("DELETE FROM closed_dates WHERE day=%s", (day,))
            elif action == "doctor":
                name = clean_name(form.get("name", ""))[:120]
                days = [int(d) for d in form.getlist("weekdays") if d in "0123456"]
                if not name or not days:
                    raise ValueError("Enter the doctor's name and days.")
                if not is_english_name(name):
                    raise ValueError(ENGLISH_ONLY)
                starts, ends = read_range("starts", "ends", required=True)
                photo = read_photo(request.files.get("photo"))
                new_id = connection.execute(
                    "INSERT INTO doctors (name, specialty, weekdays, starts, ends) "
                    "VALUES (%s,%s,%s,%s,%s) RETURNING doctor_id",
                    (name, form.get("specialty", "")[:100], days, starts, ends)).fetchone()[0]
                save_photo(connection, new_id, form.get("preset"), photo)
            elif action == "photo":
                photo = read_photo(request.files.get("photo"))
                if not photo and not form.get("preset"):
                    raise ValueError("Choose a photo or a sample avatar.")
                save_photo(connection, form.get("id", type=int), form.get("preset"), photo)
            elif action == "remove_doctor":
                connection.execute("UPDATE doctors SET is_active=FALSE WHERE doctor_id=%s",
                                   (form.get("id", type=int),))
            elif action == "test":
                start, end = read_range("from_time", "to_time")
                report = form.get("report_hours", type=int)
                if report is not None and not 0 <= report <= 2000:
                    raise ValueError("Report time must be 0 to 2000 hours.")
                connection.execute(
                    "UPDATE tests SET from_time=%s, to_time=%s, report_hours=%s, "
                    "preparation=%s WHERE test_id=%s",
                    (start, end, report, form.get("preparation", "").strip()[:200],
                     form.get("id", type=int)))

        if request.method == "POST":
            save(update)
            return redirect(url_for("lab_timings"))
        with get_db_connection() as connection:
            return render_template("lab_timings.html", **timing_data(connection))
