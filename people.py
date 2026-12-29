"""Avatars, doctor availability and the appointment spotlight."""
from datetime import timedelta

from flask import Response, abort, g, url_for

import clock
from db import get_db_connection

PRESETS = {"doctor_f1": "Female doctor 1", "doctor_f2": "Female doctor 2",
           "doctor_m1": "Male doctor 1", "doctor_m2": "Male doctor 2"}
SHORT_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def initials(name):
    words = [w for w in (name or "").split() if not w.lower().startswith("dr")]
    return "".join(w[0] for w in words[:2]).upper() or "?"


def patient_avatar(gender):
    """A sample portrait by gender; other values get initials instead."""
    name = {"Male": "patient_m", "Female": "patient_f"}.get(gender)
    return url_for("static", filename=f"images/avatars/{name}.webp") if name else None


def patient_picture(patient_id, gender=None):
    """For staff pages: the patient's own picture, else the sample portrait."""
    if "patients_with_photo" not in g:
        with get_db_connection() as c:
            g.patients_with_photo = {r[0] for r in c.execute("SELECT patient_id FROM patient_photos")}
    if patient_id in g.patients_with_photo:
        return url_for("staff_patient_photo", patient_id=patient_id)
    return patient_avatar(gender)


def send_patient_photo(patient_id):
    with get_db_connection() as c:
        row = c.execute("SELECT kind, image FROM patient_photos WHERE patient_id = %s",
                        (patient_id,)).fetchone()
    if not row:
        abort(404)
    return Response(bytes(row[1]), mimetype=row[0],
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


def read_photo(upload):
    """(kind, bytes) for a JPG, PNG or WEBP under 1 MB, or None when nothing was chosen."""
    data = upload.read(1024 * 1024 + 1) if upload else b""
    if not data:
        return None
    if data.startswith(b"\x89PNG\r\n"):
        kind = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        kind = "image/jpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = "image/webp"
    else:
        raise ValueError("The doctor photo must be a JPG, PNG or WEBP picture.")
    if len(data) > 1024 * 1024:
        raise ValueError("The doctor photo must be smaller than 1 MB.")
    return kind, data


def save_photo(connection, doctor_id, preset, photo):
    preset = preset if preset in PRESETS else None
    if not photo and not preset:
        return
    kind, data = photo or (None, None)
    connection.execute(
        "INSERT INTO doctor_photos VALUES (%s,%s,%s,%s) ON CONFLICT (doctor_id) DO UPDATE "
        "SET preset = EXCLUDED.preset, kind = EXCLUDED.kind, image = EXCLUDED.image",
        (doctor_id, None if photo else preset, kind, data))


def doctors_today(portal=False):
    """Every active doctor with today's status."""
    now = clock.now()
    with get_db_connection() as c:
        rows = c.execute(
            "SELECT d.doctor_id, d.name, d.specialty, d.weekdays, d.starts, d.ends, "
            "p.preset, p.image IS NOT NULL FROM doctors d "
            "LEFT JOIN doctor_photos p USING (doctor_id) WHERE d.is_active ORDER BY d.name").fetchall()
        closed = c.execute("SELECT 1 FROM closed_dates WHERE day = %s", (now.date(),)).fetchone()
    out = []
    for key, name, specialty, days, starts, ends, preset, uploaded in rows:
        today = not closed and now.weekday() in days
        if today and starts <= now.time() < ends:
            state, note = "on", f"Available until {ends:%I:%M %p}"
        elif today and now.time() < starts:
            state, note = "later", f"From {starts:%I:%M %p} today"
        else:
            state, note = "off", "Not available now"
            for step in range(1, 8):
                day = (now + timedelta(days=step)).weekday()
                if day in days:
                    note = f"Next: {SHORT_DAYS[day]} {starts:%I:%M %p}"
                    break
        photo = None
        if uploaded:
            photo = url_for("portal.doctor_photo" if portal else "doctor_photo", doctor_id=key)
        elif preset in PRESETS:
            photo = url_for("static", filename=f"images/avatars/{preset}.webp")
        out.append(dict(id=key, name=name, specialty=specialty or "Doctor", photo=photo,
                        initials=initials(name), state=state, note=note,
                        hours=f"{starts:%I:%M %p} - {ends:%I:%M %p}",
                        days=[(SHORT_DAYS[i][:2], i in days, i == now.weekday()) for i in range(7)]))
    order = {"on": 0, "later": 1, "off": 2}
    return sorted(out, key=lambda d: order[d["state"]])


def spotlight(role):
    """The next appointment. Front desk and admin only, like the Appointments page."""
    if role not in ("admin", "receptionist"):
        return None
    now = clock.now()
    with get_db_connection() as c:
        row = c.execute(
            "SELECT p.patient_id, p.full_name, p.gender, p.date_of_birth, a.visit_at, a.status, "
            "(SELECT string_agg(test_name, ', ') FROM tests WHERE test_id = ANY(a.test_ids)), d.name "
            "FROM appointments a JOIN patients p USING (patient_id) "
            "LEFT JOIN doctors d ON d.doctor_id = a.doctor_id "
            "WHERE a.status <> 'Cancelled' AND a.sample_id IS NULL AND a.visit_at >= %s "
            "ORDER BY a.visit_at LIMIT 1", (now - timedelta(hours=1),)).fetchone()
    if not row:
        return {}
    patient_id, name, gender, born, at, status, tests, doctor = row
    age = born and now.year - born.year - ((now.month, now.day) < (born.month, born.day))
    return dict(name=name, gender=gender, age=age, status=status, tests=tests, doctor=doctor,
                day="Today" if at.date() == now.date() else f"{at:%a, %d %b}", time=f"{at:%I:%M %p}",
                photo=patient_picture(patient_id, gender if age is None or age >= 18 else None),
                initials=initials(name))


def send_photo(doctor_id):
    with get_db_connection() as c:
        row = c.execute("SELECT kind, image FROM doctor_photos WHERE doctor_id = %s "
                        "AND image IS NOT NULL", (doctor_id,)).fetchone()
    if not row:
        abort(404)
    return Response(bytes(row[1]), mimetype=row[0], headers={"X-Content-Type-Options": "nosniff"})


def add_people(app):
    app.add_url_rule("/doctor-photo/<int:doctor_id>", "doctor_photo", send_photo)
    app.add_url_rule("/patient-photo/<int:patient_id>", "staff_patient_photo", send_patient_photo)
    for helper in (doctors_today, spotlight, patient_avatar, patient_picture, initials):
        app.add_template_global(helper)
    app.add_template_global(PRESETS, "doctor_presets")
