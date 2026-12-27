"""Numbers for the dashboard charts. Simple queries; the counting is done here."""
from collections import Counter
from datetime import timedelta

import clock
from db import get_db_connection

STAGES = ["Registered", "Collected", "Received at Laboratory", "Under Testing",
          "Testing Completed", "Report Ready", "Delivered"]


def dashboard_data(role):
    now = clock.now()
    days = [now.date() - timedelta(days=n) for n in range(29, -1, -1)]
    with get_db_connection() as c:
        def rows(sql, *values):
            return c.execute(sql, values).fetchall()
        stages = dict(rows("SELECT current_status, COUNT(*) FROM samples GROUP BY current_status"))
        specimens = rows("SELECT specimen_type, COUNT(*) FROM samples "
                         "GROUP BY specimen_type ORDER BY COUNT(*) DESC")
        recent = [r[0] for r in rows(
            "SELECT collection_date FROM samples WHERE collection_date >= %s", days[0])]
        tests = rows(
            "SELECT t.test_name, COUNT(*), SUM(st.price) FROM sample_tests st "
            "JOIN tests t ON t.test_id = st.test_id "
            "JOIN samples s ON s.sample_id = st.sample_id "
            "WHERE st.test_status <> 'Cancelled' "
            "AND s.current_status NOT IN ('Rejected', 'Cancelled') "
            "GROUP BY t.test_name ORDER BY COUNT(*) DESC")
        verified, ordered = rows(
            "SELECT COUNT(tr.verified_at), COUNT(*) FROM sample_tests st "
            "LEFT JOIN test_results tr ON tr.sample_test_id = st.sample_test_id "
            "WHERE st.test_status <> 'Cancelled'")[0]
        times = rows(
            "SELECT s.collection_date, tr.verified_at FROM test_results tr "
            "JOIN sample_tests st ON st.sample_test_id = tr.sample_test_id "
            "JOIN samples s ON s.sample_id = st.sample_id "
            "WHERE tr.verified_at IS NOT NULL ORDER BY tr.verified_at DESC LIMIT 40")
        patients = rows("SELECT date_of_birth, gender FROM patients")

    per_day = Counter(moment.date() for moment in recent)
    hours = Counter(moment.hour for moment in recent)
    weekdays = Counter(moment.weekday() for moment in recent)
    ages = Counter()
    for born, _ in patients:
        if born:
            age = now.year - born.year - ((now.month, now.day) < (born.month, born.day))
            ages["0-17" if age < 18 else "18-30" if age <= 30 else
                 "31-45" if age <= 45 else "46-60" if age <= 60 else "60+"] += 1
    live = sum(stages.get(name, 0) for name in STAGES)

    def percent(part, whole):
        return round(100 * part / whole) if whole else 0

    return {
        "daily": [[f"{d:%d %b}", per_day[d]] for d in days],
        "rings": [["Tests verified", percent(verified, ordered), f"{verified} of {ordered}"],
                  ["Reports ready", percent(stages.get("Report Ready", 0) + stages.get("Delivered", 0), live),
                   "ready or delivered"],
                  ["Delivered", percent(stages.get("Delivered", 0), live), "of live samples"]],
        "stages": [[name, stages.get(name, 0)] for name in STAGES],
        "specimens": [list(r) for r in specimens[:6]],
        "tests": [[r[0], r[1]] for r in tests[:7]],
        # Money is for the admin only.
        "value": sorted(([r[0], float(r[2] or 0)] for r in tests),
                        key=lambda r: -r[1])[:5] if role == "admin" else [],
        "ages": [[k, ages[k]] for k in ("0-17", "18-30", "31-45", "46-60", "60+")],
        "gender": [list(r) for r in Counter(g or "Not given" for _, g in patients).most_common()],
        "hours": [[f"{h:02d}", hours[h]] for h in range(24)],
        "weekdays": [[n, weekdays[i]] for i, n in enumerate(
            ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])],
        "turnaround": [round((done - got).total_seconds() / 3600, 1)
                       for got, done in reversed(times)],
    }
