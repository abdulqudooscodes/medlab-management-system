"""Things the admin can change without touching code."""
import logging
import os

from flask import (
    abort, flash, g, has_app_context, redirect, render_template, request, url_for
)
from werkzeug.security import check_password_hash

import clock
from db import get_db_connection
from names import MESSAGE as ENGLISH_ONLY, clean_name, is_english_name

TEXT = {"lab_name": "Lab name", "address": "Address", "phone": "Lab phone",
        "receipt_note": "Note at the bottom of receipts",
        "report_subtitle": "Report: line under the lab name",
        "report_footer": "Report: footer line",
        "country_code": "Country code for SMS and WhatsApp"}
PAY = {"pay_jazzcash": "JazzCash number and title",
       "pay_easypaisa": "Easypaisa number and title",
       "pay_bank": "Raast ID or IBAN, bank and title"}
SWITCHES = {"advance_required": "Online booking needs advance payment",
            "register_on": "New patients can register online",
            "booking_on": "Online appointment booking",
            "email_on": "Send emails", "sms_on": "Send SMS",
            "two_person": "A different user must verify each result"}
NUMBERS = {"max_days": ("Book up to how many days ahead", 1, 180, "30"),
           "max_pending": ("Unconfirmed appointments per patient", 1, 20, "3")}


def load():
    # Read once per page request.
    if has_app_context() and "lab_values" in g:
        return g.lab_values
    values = {**{k: "" for k in TEXT}, "lab_name": "MEDLAB",
              "report_subtitle": "Medical Laboratory",
              "report_footer": "Accurate Results. Better Healthcare.",
              "country_code": "92", "timezone": clock.DEFAULT,
              **{k: os.getenv(k.upper(), "") for k in PAY},
              **{k: "1" for k in SWITCHES},
              "two_person": "0",
              **{k: v[3] for k, v in NUMBERS.items()}}
    try:
        with get_db_connection() as connection:
            values.update(connection.execute(
                "SELECT name, value FROM app_settings").fetchall())
    except Exception:
        logging.getLogger("medlab").exception("Settings could not be loaded.")
    clock.set_zone(values["timezone"])
    if has_app_context():
        g.lab_values = values
    return values


def add_settings_routes(app):
    app.context_processor(lambda: {"lab": load()})

    @app.before_request
    def use_lab_timezone():
        if request.endpoint != "static":
            load()

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        if g.current_user["role"] != "admin":
            abort(403)
        if request.method == "POST":
            form, old = request.form, load()
            new = {k: form.get(k, "").strip()[:200] for k in (*TEXT, *PAY)}
            new.update({k: "1" if form.get(k) else "0" for k in SWITCHES})
            for key, (label, low, high, _) in NUMBERS.items():
                number = form.get(key, type=int)
                if number is None or not low <= number <= high:
                    flash(f"{label}: enter {low} to {high}.", "error")
                    return redirect(url_for("settings"))
                new[key] = str(number)
            if not new["lab_name"]:
                flash("Lab name is required.", "error")
                return redirect(url_for("settings"))
            new["lab_name"] = clean_name(new["lab_name"])
            if not is_english_name(new["lab_name"]):
                flash(ENGLISH_ONLY, "error")
                return redirect(url_for("settings"))
            new["timezone"] = form.get("timezone", "")
            if new["timezone"] not in clock.ZONES:
                flash("Choose a time zone from the list.", "error")
                return redirect(url_for("settings"))
            if not (new["country_code"].isdecimal() and len(new["country_code"]) <= 4):
                flash("Country code: digits only, for example 92.", "error")
                return redirect(url_for("settings"))
            with get_db_connection() as connection:
                # Changing where money goes needs the password again.
                if any(new[k] != old[k] for k in PAY):
                    row = connection.execute(
                        "SELECT password_hash FROM users WHERE user_id = %s",
                        (g.current_user["user_id"],)).fetchone()
                    if not check_password_hash(row[0], form.get("password", "")):
                        flash("Enter your password to change payment accounts. "
                              "Nothing was saved.", "error")
                        return redirect(url_for("settings"))
                for name, value in new.items():
                    connection.execute(
                        "INSERT INTO app_settings VALUES (%s, %s) ON CONFLICT (name) "
                        "DO UPDATE SET value = EXCLUDED.value", (name, value))
            flash("Settings saved.", "success")
            return redirect(url_for("settings"))
        return render_template("settings.html", values=load(), text=TEXT, pay=PAY,
                               switches=SWITCHES, numbers=NUMBERS,
                               zones=clock.ZONES)
