"""HIGH / LOW flag for a result. CHECK = staff must compare it by hand."""
import re

NUMBER = r"(-?\d+(?:\.\d+)?)"
UNIT = (r"(?:\s*(?:%|[x\u00d7]?\s*10\^\d+\s*/\s*[A-Za-z\u00b5\u03bc]+"
        r"|/?\s*[A-Za-z\u00b5\u03bc][A-Za-z\u00b5\u03bc0-9.^\u00b2]*(?:\s*/\s*[A-Za-z0-9.^\u00b2]+)*))?")
LABEL = r"\b(?:male|female|m|f)\b"


def _clean(text):
    text = str(text or "").strip()
    for dash in ("\u2013", "\u2014", "~"):
        text = text.replace(dash, "-")
    return re.sub(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?![\d,])",
                  lambda m: m[0].replace(",", ""), text)


def result_flag(value, reference, gender=None):
    """Return "HIGH", "LOW", "CHECK" or "" (normal, or not a numeric test)."""
    value, text = _clean(value), _clean(reference)
    if not re.search(r"\d", value) or not re.search(r"\d", text):
        return ""
    found = re.fullmatch(NUMBER + UNIT, value, re.I)
    if not found:
        return "CHECK"
    measured = float(found[1])
    labelled = re.findall(
        r"(" + LABEL + r")\s*[:=]?\s*(.*?)(?=" + LABEL + r"|[;|]|$)", text, re.I)
    if labelled:
        own = {"male": "m", "female": "f"}.get(str(gender or "").lower())
        text = next((part.strip(" ,/;") for label, part in labelled
                     if label[0].lower() == own), "")
    between = re.fullmatch(NUMBER + UNIT + r"\s*(?:-|to)\s*" + NUMBER + UNIT, text, re.I)
    if between:
        low, high = float(between[1]), float(between[2])
        return "LOW" if measured < low else "HIGH" if measured > high else ""
    limit = re.fullmatch(r"(<=|>=|<|>|\u2264|\u2265|up\s*to)\s*" + NUMBER + UNIT, text, re.I)
    if limit:
        sign, bound = limit[1].lower(), float(limit[2])
        if sign == "<":
            return "HIGH" if measured >= bound else ""
        if sign == ">":
            return "LOW" if measured <= bound else ""
        if sign in (">=", "\u2265"):
            return "LOW" if measured < bound else ""
        return "HIGH" if measured > bound else ""
    return "CHECK"
