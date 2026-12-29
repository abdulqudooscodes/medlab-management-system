"""Data for the patient's own dashboard. Every query is limited to one patient."""
from datetime import date, timedelta

import clock
from db import get_db_connection
from organ_scan import ORGANS, organ_of


def number(value):
    """The value as a number for the chart, or None for words such as Positive."""
    try:
        n = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return n if abs(n) < 1e12 else None


def build(results, tests, visits):
    """results: released rows as the portal selects them; tests: all of this patient's booked tests."""
    released = {(r[1], r[2]) for r in results}
    organs = {}

    def organ(test_name):
        key = organ_of(test_name) or "blood"
        name = next(o[1] for o in ORGANS if o[0] == key).split(" (")[0]
        if not organ_of(test_name):
            key, name = "other", "Other tests"
        return organs.setdefault(key, {"key": key, "name": name, "ready": [], "waiting": []})

    for r in results:
        organ(r[2])["ready"].append({"id": r[0], "test": r[2], "value": f"{r[3]} {r[4] if r[4] and r[4] != '-' else ''}".strip(),
                                     "ref": r[5] or "not given", "date": r[6].strftime("%d %b %Y"),
                                     "num": number(r[3])})
    for code, test_name, status in tests:
        if (code, test_name) not in released:
            organ(test_name)["waiting"].append([code, test_name, status])
    return {"organs": list(organs.values()), "waiting": sum(len(o["waiting"]) for o in organs.values()), "visits": visits}


def patient_view(patient_id, results):
    with get_db_connection() as c:
        tests = c.execute("""
            SELECT s.sample_code, t.test_name, s.current_status
            FROM sample_tests st
            JOIN samples s ON s.sample_id = st.sample_id
            JOIN tests t ON t.test_id = st.test_id
            WHERE s.patient_id = %s AND st.test_status <> 'Cancelled'
              AND s.current_status NOT IN ('Rejected', 'Cancelled')
            ORDER BY s.collection_date DESC
        """, (patient_id,)).fetchall()
        visits = c.execute(
            "SELECT a.visit_at, a.status, d.name, d.specialty, d.doctor_id, p.preset, "
            "p.image IS NOT NULL FROM appointments a "
            "LEFT JOIN doctors d ON d.doctor_id = a.doctor_id "
            "LEFT JOIN doctor_photos p ON p.doctor_id = a.doctor_id "
            "WHERE a.patient_id = %s ORDER BY a.visit_at DESC LIMIT 4", (patient_id,)).fetchall()
        dates = c.execute(
            "SELECT s.collection_date FROM sample_tests st JOIN samples s USING (sample_id) "
            "WHERE s.patient_id = %s AND st.test_status <> 'Cancelled' "
            "AND s.current_status NOT IN ('Rejected', 'Cancelled')", (patient_id,)).fetchall()
    return {**build(results, tests, visits), **timeline([d[0] for d in dates], visits)}


def timeline(dates, visits):
    """Tests per month for the last 8 months, and the week of the visit to show."""
    now = clock.now()
    months = []
    for back in range(7, -1, -1):
        year, month = divmod(now.year * 12 + now.month - 1 - back, 12)
        count = sum(1 for d in dates if d and (d.year, d.month) == (year, month + 1))
        months.append((date(year, month + 1, 1).strftime("%b"), count))
    ahead = sorted(v[0] for v in visits if v[0] >= now and v[1] != "Cancelled")
    focus = ahead[0].date() if ahead else now.date()
    monday = focus - timedelta(days=focus.weekday())
    week = [(f"{d:%a}", d.day, d == focus) for d in (monday + timedelta(days=i) for i in range(7))]
    return {"months": months, "week": week, "week_month": f"{focus:%B %Y}"}
