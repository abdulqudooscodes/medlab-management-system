"""Data for the patient's own dashboard. Every query is limited to one patient."""
from db import get_db_connection
from organ_scan import ORGANS, organ_of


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
                                     "ref": r[5] or "not given", "date": r[6].strftime("%d %b %Y")})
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
            "SELECT visit_at, status FROM appointments WHERE patient_id = %s "
            "ORDER BY appointment_id DESC LIMIT 3", (patient_id,)).fetchall()
    return build(results, tests, visits)
