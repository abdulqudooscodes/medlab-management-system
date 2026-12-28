"""Patient portal: patients sign up with a one-time code and see their reports."""
import os
import re
import secrets
import threading
from panels import readable
from datetime import date, timedelta

from flask import (
    Blueprint, abort, current_app, flash, g, redirect,
    render_template, request, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash

from appointments import add_portal_routes
from patient_view import patient_view
from people import patient_avatar, read_photo, send_photo
from db import get_db_connection
from names import MESSAGE as ENGLISH_ONLY, clean_name, is_english_name
from settings import load
from notify import deliver, email_ready, notify
from security import clear_failures, is_locked, record_failure

# Patients only see results for samples that have been released.
RELEASED_STATUSES = ["Report Ready", "Delivered"]

LOCKED_MESSAGE = "Too many failed attempts. Please try again in 15 minutes."

# Wrong tries from one address across all Patient IDs. Higher than the limit
# for one ID, because many patients can share one internet connection.
ADDRESS_LIMIT = 20


def create_portal(build_report_pdf):
    portal = Blueprint("portal", __name__, url_prefix="/portal")

    @portal.before_request
    def require_patient():
        if request.endpoint in {"portal.login", "portal.signup", "portal.register",
                                "portal.forgot"}:
            return None

        patient_id = session.get("portal_patient_id")
        if not patient_id:
            return redirect(url_for("portal.login"))

        with get_db_connection() as connection:
            row = connection.execute("""
                SELECT p.full_name, a.password_hash, p.gender, p.date_of_birth,
                       EXISTS (SELECT 1 FROM patient_photos f WHERE f.patient_id = a.patient_id)
                FROM patient_portal a
                JOIN patients p ON p.patient_id = a.patient_id
                WHERE a.patient_id = %s
            """, (patient_id,)).fetchone()

        # A password reset ends older sessions.
        if not row or not row[1] or row[1][-16:] != session.get("portal_key"):
            session.clear()
            return redirect(url_for("portal.login"))

        # Own picture first; else a sample portrait for adults; else initials.
        born, today = row[3], date.today()
        adult = not born or today.year - born.year - ((today.month, today.day) < (born.month, born.day)) >= 18
        photo = (url_for("portal.photo", v=secrets.token_hex(4)) if row[4]
                 else patient_avatar(row[2]) if adult else None)
        g.patient = {"patient_id": patient_id, "full_name": row[0], "photo": photo, "own_photo": row[4]}
        return None

    def sign_in(patient_id, password_hash):
        session.clear()
        session.permanent = True
        session["portal_patient_id"] = patient_id
        session["portal_key"] = password_hash[-16:]

    @portal.route("/signup", methods=["GET", "POST"])
    def signup():
        if request.method == "POST":
            patient_input = request.form.get("patient_id", "").strip()
            code = request.form.get("code", "").strip().upper()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            key = ("signup", request.remote_addr, patient_input)
            address = ("portal-address", request.remote_addr)

            if is_locked(key) or is_locked(address, ADDRESS_LIMIT):
                flash(LOCKED_MESSAGE, "error")
            elif not (patient_input.isdecimal() and len(patient_input) <= 9):
                flash("Please enter a valid Patient ID.", "error")
            elif "@" not in email or len(email) > 120:
                flash("Please enter a valid email address.", "error")
            elif len(password) < 8:
                flash("Password must be at least 8 characters.", "error")
            elif password != request.form.get("confirm_password", ""):
                flash("Passwords do not match.", "error")
            else:
                patient_id = int(patient_input)
                try:
                    with get_db_connection() as connection:
                        row = connection.execute("""
                            SELECT code_hash
                            FROM patient_portal
                            WHERE patient_id = %s
                              AND code_expires_at > CURRENT_TIMESTAMP
                            FOR UPDATE
                        """, (patient_id,)).fetchone()

                        if row and row[0] and check_password_hash(row[0], code):
                            password_hash = generate_password_hash(password)
                            connection.execute("""
                                UPDATE patient_portal
                                SET email = %s, password_hash = %s,
                                    code_hash = NULL, code_expires_at = NULL
                                WHERE patient_id = %s
                            """, (email, password_hash, patient_id))
                            # Notifications go to the patient's record.
                            connection.execute(
                                "UPDATE patients SET email = %s WHERE patient_id = %s "
                                "AND COALESCE(email, '') = ''", (email, patient_id))
                        else:
                            password_hash = None

                    if password_hash:
                        clear_failures(key)
                        sign_in(patient_id, password_hash)
                        flash("Your account is ready.", "success")
                        return redirect(url_for("portal.home"))

                    record_failure(key)
                    record_failure(address)
                    flash("The Patient ID or access code is incorrect or expired.", "error")

                except Exception as error:
                    if getattr(error, "sqlstate", None) == "23505":
                        flash("This email is already used by another account.", "error")
                    else:
                        current_app.logger.exception("Patient sign-up failed.")
                        flash("Unable to create the account. Please try again.", "error")

        return render_template("portal/signup.html")

    @portal.route("/register", methods=["GET", "POST"])
    def register():
        if load()["register_on"] != "1":
            flash("Online registration is closed. Please visit the lab.", "error")
            return redirect(url_for("portal.login"))
        if request.method == "POST":
            form = {k: request.form.get(k, "").strip() for k in
                    ("full_name", "phone", "dob", "gender", "email")}
            form["full_name"] = clean_name(form["full_name"])
            email = form["email"].lower()
            password = request.form.get("password", "")
            key = ("register", request.remote_addr)
            try:
                born = date.fromisoformat(form["dob"])
            except ValueError:
                born = None
            digits = re.sub(r"\D", "", form["phone"])

            if is_locked(key):
                flash("Too many new accounts. Please try again in 15 minutes.", "error")
            elif not 2 <= len(form["full_name"]) <= 120:
                flash("Please enter your full name.", "error")
            elif not is_english_name(form["full_name"]):
                flash(ENGLISH_ONLY, "error")
            elif not (10 <= len(digits) <= 15 and len(form["phone"]) <= 30):
                flash("Please enter a valid phone number.", "error")
            elif not born or not date(1900, 1, 1) <= born <= date.today():
                flash("Please enter a valid date of birth.", "error")
            elif form["gender"] not in ("Male", "Female", "Other", "Prefer not to say"):
                flash("Please select a gender.", "error")
            elif "@" not in email or len(email) > 120:
                flash("Please enter a valid email address.", "error")
            elif len(password) < 8:
                flash("Password must be at least 8 characters.", "error")
            else:
                try:
                    password_hash = generate_password_hash(password)
                    with get_db_connection() as connection:
                        # Same phone and birth date: probably an existing patient.
                        if connection.execute("""
                            SELECT 1 FROM patients
                            WHERE date_of_birth = %s AND RIGHT(
                                regexp_replace(phone, '[^0-9]', '', 'g'), 10) = %s
                        """, (born, digits[-10:])).fetchone():
                            record_failure(key)
                            flash("You may already be registered. Please ask "
                                  "reception for an access code.", "error")
                            return render_template("portal/register.html")
                        patient_id = connection.execute("""
                            INSERT INTO patients
                                (full_name, date_of_birth, gender, phone, email)
                            VALUES (%s, %s, %s, %s, %s)
                            RETURNING patient_id
                        """, (form["full_name"], born, form["gender"],
                              form["phone"], email)).fetchone()[0]
                        connection.execute("""
                            INSERT INTO patient_portal
                                (patient_id, email, password_hash)
                            VALUES (%s, %s, %s)
                        """, (patient_id, email, password_hash))
                    record_failure(key)  # counts towards the limit
                    notify(patient_id, f"Welcome to MEDLAB. Your Patient ID is {patient_id}.")
                    sign_in(patient_id, password_hash)
                    flash(f"Account created. Your Patient ID is {patient_id}.", "success")
                    return redirect(url_for("portal.appointments"))
                except Exception as error:
                    if getattr(error, "sqlstate", None) == "23505":
                        flash("This email already has an account. Please sign in.", "error")
                    else:
                        current_app.logger.exception("Patient registration failed.")
                        flash("Unable to create the account. Please try again.", "error")

        return render_template("portal/register.html")

    @portal.route("/forgot", methods=["GET", "POST"])
    def forgot():
        lab = load()
        # Self-service needs email or SMS to be set up.
        can_send = bool(
            (lab["email_on"] == "1" and email_ready())
            or (lab["sms_on"] == "1" and os.getenv("SMS_URL")))

        if request.method == "POST" and can_send:
            email = request.form.get("email", "").strip().lower()
            key = ("forgot", request.remote_addr)
            if is_locked(key):
                flash("Too many requests. Please try again in 15 minutes.", "error")
                return render_template("portal/forgot.html", can_send=can_send)
            record_failure(key)  # every request counts towards the limit

            alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
            # Never build this link from the request: its Host can be faked.
            base = os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL")
            link = (base.rstrip("/") + url_for("portal.signup") if base
                    else "Open the patient portal.")
            messages = []

            with get_db_connection() as connection:
                # A family may share one email: each patient gets their own code.
                rows = connection.execute("""
                    SELECT a.patient_id, p.phone
                    FROM patient_portal a
                    JOIN patients p ON p.patient_id = a.patient_id
                    WHERE a.email = %s
                    LIMIT 6
                """, (email,)).fetchall()
                for patient_id, phone in rows:
                    code = "".join(secrets.choice(alphabet) for _ in range(8))
                    connection.execute("""
                        UPDATE patient_portal
                        SET code_hash = %s,
                            code_expires_at = CURRENT_TIMESTAMP + %s
                        WHERE patient_id = %s
                    """, (generate_password_hash(code), timedelta(minutes=30), patient_id))
                    messages.append((phone, f"MEDLAB password reset. Patient ID: {patient_id}. "
                                            f"Code: {code} (valid 30 minutes). {link}"))

            for phone, message in messages:
                threading.Thread(target=deliver, args=(email, phone, message)).start()

            # Same answer either way, so nobody can find out who has an account.
            flash("If this email has an account, a reset code has been sent.", "success")
            return redirect(url_for("portal.signup"))

        return render_template("portal/forgot.html", can_send=can_send)

    @portal.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            patient_input = request.form.get("patient_id", "").strip()
            password = request.form.get("password", "")
            number = (int(patient_input)
                      if patient_input.isdecimal() and len(patient_input) <= 9 else 0)
            key = ("portal", request.remote_addr, number)
            address = ("portal-address", request.remote_addr)

            if is_locked(key) or is_locked(address, ADDRESS_LIMIT):
                flash(LOCKED_MESSAGE, "error")
            else:
                try:
                    with get_db_connection() as connection:
                        row = connection.execute("""
                            SELECT patient_id, password_hash
                            FROM patient_portal
                            WHERE patient_id = %s
                        """, (number,)).fetchone()

                    if row and row[1] and check_password_hash(row[1], password):
                        clear_failures(key)
                        sign_in(row[0], row[1])
                        return redirect(url_for("portal.home"))

                    record_failure(key)
                    record_failure(address)
                    flash("Invalid Patient ID or password.", "error")

                except Exception:
                    current_app.logger.exception("Patient sign-in failed.")
                    flash("Unable to sign in right now. Please try again.", "error")

        return render_template("portal/login.html")

    @portal.route("/photo", methods=["GET", "POST"])
    def photo():
        # Always the signed-in patient's own picture, never an ID from the request.
        patient_id = g.patient["patient_id"]
        if request.method == "GET":
            with get_db_connection() as connection:
                row = connection.execute(
                    "SELECT kind, image FROM patient_photos WHERE patient_id = %s", (patient_id,)).fetchone()
            if not row:
                abort(404)
            return current_app.response_class(
                bytes(row[1]), mimetype=row[0],
                headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})

        if request.form.get("remove"):
            with get_db_connection() as connection:
                connection.execute("DELETE FROM patient_photos WHERE patient_id = %s", (patient_id,))
            flash("Your picture was removed.", "success")
            return redirect(url_for("portal.home"))

        try:
            picture = read_photo(request.files.get("photo"))
        except ValueError:
            picture = None
        if not picture:
            flash("Please choose a JPG, PNG or WEBP picture smaller than 1 MB.", "error")
            return redirect(url_for("portal.home"))
        with get_db_connection() as connection:
            connection.execute(
                "INSERT INTO patient_photos VALUES (%s,%s,%s) ON CONFLICT (patient_id) "
                "DO UPDATE SET kind = EXCLUDED.kind, image = EXCLUDED.image", (patient_id, *picture))
        flash("Your picture was saved.", "success")
        return redirect(url_for("portal.home"))

    @portal.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("portal.login"))

    @portal.route("/")
    def home():
        with get_db_connection() as connection:
            results = connection.execute("""
                SELECT tr.result_id, s.sample_code, t.test_name,
                       tr.result_value, tr.unit, tr.reference_range,
                       tr.verified_at
                FROM test_results tr
                JOIN sample_tests st ON st.sample_test_id = tr.sample_test_id
                JOIN samples s ON s.sample_id = st.sample_id
                JOIN tests t ON t.test_id = st.test_id
                WHERE s.patient_id = %s
                  AND s.current_status = ANY(%s)
                  AND st.test_status = 'Completed'
                  AND tr.verified_at IS NOT NULL
                ORDER BY tr.verified_at DESC, tr.result_id DESC
            """, (g.patient["patient_id"], RELEASED_STATUSES)).fetchall()

        results = [(*r[:3], readable(r[3]), *r[4:]) for r in results]
        return render_template("portal/home.html", results=results,
                               **patient_view(session["portal_patient_id"], results))

    @portal.route("/report/<int:result_id>")
    def report(result_id):
        if result_id <= 0 or result_id > 2147483647:
            abort(404)
        return build_report_pdf(
            result_id,
            patient_id=g.patient["patient_id"],
            statuses=RELEASED_STATUSES,
            back="portal.home"
        )

    portal.add_url_rule("/doctor-photo/<int:doctor_id>", "doctor_photo", send_photo)
    add_portal_routes(portal)
    return portal
