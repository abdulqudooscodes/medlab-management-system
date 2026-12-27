"""Tests with several values (CBC, LFT ...). Ranges are typical adult values: check them with your lab."""
from flags import result_flag

MARK = "PANEL\n"
MF = "Male: {}; Female: {}"
PANELS = {
    "CBC": [("Haemoglobin", "g/dL", MF.format("13-17", "12-15")), ("WBC", "10^3/uL", "4-11"),
            ("RBC", "10^6/uL", MF.format("4.5-5.9", "4.0-5.2")), ("Platelets", "10^3/uL", "150-450"),
            ("HCT", "%", MF.format("40-50", "36-46")), ("MCV", "fL", "80-100")],
    "LFT": [("Bilirubin Total", "mg/dL", "0.2-1.2"), ("ALT (SGPT)", "U/L", "7-56"),
            ("AST (SGOT)", "U/L", "10-40"), ("ALP", "U/L", "44-147"), ("Albumin", "g/dL", "3.5-5.0")],
    "RFT": [("Urea", "mg/dL", "15-45"), ("Creatinine", "mg/dL", MF.format("0.7-1.3", "0.6-1.1")),
            ("Uric Acid", "mg/dL", MF.format("3.4-7.0", "2.4-6.0"))],
    "LIPID": [("Total Cholesterol", "mg/dL", "<200"), ("Triglycerides", "mg/dL", "<150"),
              ("HDL", "mg/dL", ">40"), ("LDL", "mg/dL", "<100")],
    "URE": [("Colour", "", "Pale yellow"), ("pH", "", "4.5-8.0"), ("Protein", "", "Nil"),
            ("Sugar", "", "Nil"), ("Pus Cells", "/HPF", "0-5"), ("RBCs", "/HPF", "0-2")],
}


def _clean(text):
    return " ".join(str(text).replace("|", "/").split())[:60]


def pack(code, values, ranges):
    """Store the filled values as lines. Empty values are left out."""
    lines = [f"{name}|{_clean(v)}|{unit}|{_clean(r)}"
             for (name, unit, _), v, r in zip(PANELS.get(code, []), values, ranges) if v.strip()]
    return MARK + "\n".join(lines) if lines else ""


def rows(text, gender=None):
    """[(name, value, unit, range, flag)], or None for an ordinary result."""
    if not str(text).startswith(MARK):
        return None
    out = []
    for line in text[len(MARK):].splitlines():
        name, value, unit, ref = line.split("|")
        flag = result_flag(value, ref, gender)
        out.append((name, value, unit, ref, flag if flag in ("HIGH", "LOW") else ""))
    return out


def readable(text, gender=None):
    found = rows(text, gender)
    if found is None:
        return text
    return "; ".join(" ".join(x for x in (f"{n}:", v, u, f"[{f}]" if f else "") if x)
                     for n, v, u, _, f in found)
