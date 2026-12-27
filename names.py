"""Names are written in English: the PDF fonts cannot print other scripts."""

MESSAGE = "Please write the name in English."


def clean_name(text):
    """Trim, and turn phone-keyboard quotes and dashes into plain ones."""
    for fancy, plain in (("\u2018", "'"), ("\u2019", "'"), ("\u2013", "-"), ("\u2014", "-")):
        text = text.replace(fancy, plain)
    return text.strip()


def is_english_name(text):
    return text.isascii() and text.isprintable() and any(c.isalpha() for c in text)
