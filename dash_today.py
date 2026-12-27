"""Today's timeline and weekly insights for the dashboard."""
from db import get_db_connection
from core import app


def dash_today(role):
    data = {"visits": [], "insights": []}
    try:
        with get_db_connection() as c:
            samples = c.execute("""
                SELECT s.collection_date, p.full_name, s.sample_code, s.current_status
                FROM samples s JOIN patients p ON p.patient_id = s.patient_id
                WHERE s.collection_date::date = CURRENT_DATE""").fetchall()
            visits = []
            if role in ("admin", "receptionist"):
                visits = c.execute("""
                    SELECT a.visit_at, p.full_name, 'Appointment', a.status
                    FROM appointments a JOIN patients p ON p.patient_id = a.patient_id
                    WHERE a.visit_at::date = CURRENT_DATE AND a.status <> 'Cancelled'""").fetchall()
            week, before, verified, pending = c.execute("""
                SELECT
                  (SELECT COUNT(*) FROM samples WHERE collection_date::date > CURRENT_DATE - 7
                     AND collection_date::date <= CURRENT_DATE),
                  (SELECT COUNT(*) FROM samples WHERE collection_date::date > CURRENT_DATE - 14
                     AND collection_date::date <= CURRENT_DATE - 7),
                  (SELECT COUNT(*) FROM test_results WHERE verified_at::date > CURRENT_DATE - 7),
                  (SELECT COUNT(*) FROM sample_tests st
                     LEFT JOIN test_results tr ON tr.sample_test_id = st.sample_test_id
                     WHERE st.test_status <> 'Cancelled' AND tr.result_id IS NULL)""").fetchone()
    except Exception:
        app.logger.exception("Unable to load today's panel.")
        return data
    data["visits"] = [(at.strftime("%H:%M"), name, what, status)
                      for at, name, what, status in sorted(samples + visits, key=lambda r: r[0])]
    data["insights"] = [f"{week} samples in the last 7 days ({before} in the 7 days before)",
                        f"{verified} results verified in the last 7 days",
                        f"{pending} test results still pending"]
    return data


app.add_template_global(dash_today)
