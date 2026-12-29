"""Real lab numbers for the body scanner on the dashboard."""
import re

from db import get_db_connection

# key, label, x%, y% on body_scan.webp, words found in a test name. First match wins.
ORGANS = [
    ("thyroid", "Thyroid", 50, 17, r"thyroid|tsh|t3|t4|ft3|ft4|tpo"),
    ("brain", "Brain", 50, 5, r"csf|brain|prolactin|cortisol"),
    ("lungs", "Lungs", 40, 24, r"sputum|afb|tuberculosis|tb|chest|lung|genexpert|mtb"),
    ("heart", "Heart", 52.5, 27.5, r"lipid|cholesterol|triglycerides?|hdl|ldl|troponin|cardiac|ck-?mb|nt-?probnp|bnp"),
    ("liver", "Liver", 41, 33.5, r"lfts?|liver|bilirubin|alt|ast|sgpt|sgot|alkaline|hepatitis|hbsag|hbv|hcv|gamma gt|ggt|albumin(?! creatinine)"),
    ("sugar", "Sugar (pancreas)", 47, 37.8, r"sugar|glucose|hba1c|insulin|amylase|lipase|bsf|bsr"),
    ("stomach", "Stomach", 58, 35, r"stool|pylori|stomach"),
    ("kidneys", "Kidneys", 39, 39.5, r"rfts?|renal|kidney|creatinine|urea|uric|electrolytes?|sodium|potassium|chloride"),
    ("urine", "Urine", 50, 51, r"urine|urinalysis"),
    ("blood", "Blood", 77.5, 38, r"cbc|blood|ha?emoglobin|hb|esr|platelets?|malaria|typhoid|widal|crp|pt|aptt|reticulocyte|eosinophil|d-?dimer|fibrinogen|g6pd|coombs|dengue|typhidot|bleeding time"),
]


def organ_of(test_name):
    for key, _, _, _, words in ORGANS:
        if re.search(rf"(?<![a-z0-9])(?:{words})(?![a-z0-9])", test_name.lower()):
            return key
    return None


def organ_scan():
    with get_db_connection() as c:
        rows = c.execute("""
            SELECT t.test_name, s.sample_code, s.current_status, tr.result_id
            FROM sample_tests st
            JOIN tests t ON t.test_id = st.test_id
            JOIN samples s ON s.sample_id = st.sample_id
            LEFT JOIN test_results tr ON tr.sample_test_id = st.sample_test_id
            WHERE st.test_status <> 'Cancelled'
              AND s.current_status NOT IN ('Rejected', 'Cancelled')
            ORDER BY s.collection_date DESC
        """).fetchall()
    found = {key: {"key": key, "name": name, "x": x, "y": y, "total": 0, "pending": 0, "list": [], "ready": [], "tests": []}
             for key, name, x, y, _ in ORGANS}
    for test_name, code, status, result_id in rows:
        key = organ_of(test_name)
        if not key:
            continue
        organ = found[key]
        organ["total"] += 1
        if test_name not in organ["tests"]:
            organ["tests"].append(test_name)
        if result_id is not None and len(organ["ready"]) < 6:
            organ["ready"].append([code, test_name, status])
        if result_id is None:
            organ["pending"] += 1
            if len(organ["list"]) < 6:
                organ["list"].append([code, test_name, status])
    return list(found.values())