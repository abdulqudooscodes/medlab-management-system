"""Appointments: patients book and pay in advance; staff check the payment."""
import re
from datetime import datetime, timedelta
from uuid import uuid4

from flask import Response, abort, flash, g, redirect, render_template, request, url_for

import clock
from db import get_db_connection
from settings import load
from notify import notify
from timings import add_timing_routes, check_visit, timing_data


def pay_accounts():
    """Only methods with an account saved in Settings are offered."""
    lab = load()
    names = {"JazzCash": "pay_jazzcash", "Easypaisa": "pay_easypaisa",
             "Raast / Bank": "pay_bank"}
    return {n: lab[k] for n, k in names.items() if lab[k]}


def read_proof():
    """The screenshot, checked by its content and not by its file name."""
    upload = request.files.get("proof")
    data = upload.read(3 * 1024 * 1024 + 1) if upload else b""
    if data.startswith(b"\x89PNG\r\n"):
        kind = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        kind = "image/jpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = "image/webp"
    else:
        raise ValueError("Upload the payment screenshot (JPG, PNG or WEBP).")
    if len(data) > 3 * 1024 * 1024:
        raise ValueError("The screenshot must be smaller than 3 MB.")
    return kind, data


def store_proof(connection, appointment_id, proof):
    connection.execute(
        "INSERT INTO payment_proofs VALUES (%s,%s,%s) ON CONFLICT (appointment_id) "
        "DO UPDATE SET kind = EXCLUDED.kind, image = EXCLUDED.image",
        (appointment_id, *proof))


def read_payment():
    method = request.form.get("method", "")
    txn = request.form.get("txn_id", "").strip().upper()
    if not method:
        return None, None, "Unpaid"
    if method not in pay_accounts() or not re.fullmatch(r"[A-Z0-9-]{6,40}", txn):
        raise ValueError("Choose a payment method and enter a valid Transaction ID.")
    g.proof = read_proof()
    return method, txn, "Checking"


def save(action):
    try:
        with get_db_connection() as connection:
            action(connection)
        flash("Saved.", "success")
        if g.get("message"):  # sent only after the save
            notify(*g.message)
    except ValueError as error:
        flash(str(error), "error")
    except Exception as error:
        if getattr(error, "sqlstate", None) != "23505":
            raise
        flash("This Transaction ID has already been used.", "error")


def add_portal_routes(portal):
    @portal.route("/appointments", methods=["GET", "POST"])
    def appointments():
        patient_id = g.patient["patient_id"]

        def book(connection):
            lab = load()
            if lab["booking_on"] != "1":
                raise ValueError("Online booking is closed. Please call the lab.")
            advance = lab["advance_required"] == "1"
            if advance and not pay_accounts():
                raise ValueError("Online booking is not available yet. Please call the lab.")
            method, txn, paid = (None, None, "Unpaid") if advance else read_payment()
            try:
                visit = datetime.fromisoformat(request.form.get("visit_at", ""))
                ids = sorted({int(i) for i in request.form.getlist("test_ids")})
            except ValueError:
                raise ValueError("Please choose a date, time and tests.")
            now = clock.now()
            if visit.tzinfo or not now < visit <= now + timedelta(days=int(lab["max_days"])):
                raise ValueError(f"Choose a time within the next {lab['max_days']} days.")
            count, total, prices = connection.execute(
                "SELECT COUNT(*), SUM(price), array_agg(price ORDER BY test_id) FROM tests "
                "WHERE test_id = ANY(%s) AND is_active", (ids,)).fetchone()
            if not ids or count != len(ids):
                raise ValueError("Please select at least one available test.")
            doctor = request.form.get("doctor_id", type=int)
            check_visit(connection, visit, ids, doctor)
            limit = connection.execute(
                "SELECT per_hour FROM lab_settings WHERE id = 1 FOR UPDATE").fetchone()[0]
            hour = visit.replace(minute=0, second=0, microsecond=0)
            if limit and connection.execute(
                    "SELECT COUNT(*) FROM appointments WHERE status <> 'Cancelled' "
                    "AND visit_at >= %s AND visit_at < %s",
                    (hour, hour + timedelta(hours=1))).fetchone()[0] >= limit:
                raise ValueError("This hour is full. Please choose another time.")
            open_count = connection.execute(
                "SELECT COUNT(*) FROM appointments WHERE patient_id = %s "
                "AND status = 'Requested'", (patient_id,)).fetchone()[0]
            if open_count >= int(lab["max_pending"]):
                raise ValueError("You have too many pending appointments.")
            new_id = connection.execute(
                "INSERT INTO appointments (patient_id, visit_at, test_ids, total, "
                "method, txn_id, payment_status, doctor_id, prices) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "RETURNING appointment_id",
                (patient_id, visit, ids, total, method, txn, paid, doctor, prices)).fetchone()[0]
            if method:
                store_proof(connection, new_id, g.proof)
            g.message = (patient_id, f"MEDLAB: we received your appointment request "
                         f"for {visit:%d %b, %I:%M %p}. We will confirm it.")

        def pay(connection):
            method, txn, paid = read_payment()
            if not method:
                raise ValueError("Choose a payment method.")
            row = connection.execute(
                "UPDATE appointments SET method=%s, txn_id=%s, payment_status=%s "
                "WHERE appointment_id=%s AND patient_id=%s AND status <> 'Cancelled' "
                "AND payment_status IN ('Unpaid','Rejected') RETURNING appointment_id",
                (method, txn, paid, request.form.get("id", type=int), patient_id)).fetchone()
            if not row:
                raise ValueError("Payment details cannot be sent for this appointment.")
            store_proof(connection, row[0], g.proof)

        if request.method == "POST":
            save(pay if request.form.get("id") else book)
            return redirect(url_for("portal.appointments"))

        with get_db_connection() as connection:
            tests = connection.execute(
                "SELECT test_id, test_name, price FROM tests "
                "WHERE is_active ORDER BY test_name").fetchall()
            mine = connection.execute(
                "SELECT appointment_id, visit_at, total, status, payment_status "
                "FROM appointments WHERE patient_id = %s "
                "ORDER BY appointment_id DESC", (patient_id,)).fetchall()
            info = timing_data(connection)
        return render_template("portal/appointments.html", tests=tests,
                               mine=mine, accounts=pay_accounts(),
                               advance=load()["advance_required"] == "1", **info)


def add_staff_routes(app):
    @app.cli.command("send-reminders")
    def send_reminders():
        """Run once a day: reminds patients about tomorrow's appointments."""
        load()  # picks up the lab's time zone
        tomorrow = clock.now().date() + timedelta(days=1)
        with get_db_connection() as connection:
            rows = connection.execute(
                "SELECT patient_id, visit_at FROM appointments "
                "WHERE status = 'Confirmed' AND visit_at::date = %s", (tomorrow,)).fetchall()
        for patient_id, visit in rows:
            notify(patient_id, f"MEDLAB reminder: your appointment is tomorrow "
                               f"at {visit:%I:%M %p}.")
        print(f"{len(rows)} reminder(s).")

    add_timing_routes(app, save)

    @app.route("/appointments", methods=["GET", "POST"])
    def appointments():
        def update(connection):
            key = request.form.get("id", type=int)
            action = request.form.get("action")
            changes = {
                "confirm": "status='Confirmed' WHERE status='Requested'"
                           + (" AND payment_status='Paid'"
                              if load()["advance_required"] == "1" else ""),
                "cancel": "status='Cancelled' WHERE sample_id IS NULL",
                "paid": "payment_status='Paid' WHERE payment_status='Checking'",
                "reject": "payment_status='Rejected' WHERE payment_status='Checking'",
            }
            if action in changes:
                row = connection.execute(
                    f"UPDATE appointments SET {changes[action]} "
                    "AND appointment_id=%s RETURNING patient_id, visit_at", (key,)).fetchone()
                words = {"confirm": "is confirmed", "cancel": "is cancelled. Please contact the lab",
                         "paid": "payment is received",
                         "reject": "payment could not be verified. Please check the Transaction ID"}
                if not row:
                    raise ValueError("Not possible. Check the status and that "
                                     "the advance payment is marked Paid.")
                if row:
                    g.message = (row[0], f"MEDLAB: your appointment on "
                                 f"{row[1]:%d %b, %I:%M %p} {words[action]}.")
                return
            specimen = request.form.get("specimen")
            if action != "sample" or specimen not in (
                    "Blood", "Urine", "Serum", "Plasma", "Stool", "Other"):
                raise ValueError("Choose a specimen type.")
            row = connection.execute(
                "SELECT patient_id, test_ids, prices FROM appointments "
                "WHERE appointment_id=%s AND status='Confirmed' "
                "AND sample_id IS NULL FOR UPDATE", (key,)).fetchone()
            if not row:
                raise ValueError("Confirm the appointment first.")
            code = f"LAB-{clock.now():%Y%m%d}-{uuid4().hex[:10].upper()}"
            sample_id = connection.execute(
                "INSERT INTO samples (sample_code, patient_id, specimen_type) "
                "VALUES (%s,%s,%s) RETURNING sample_id",
                (code, row[0], specimen)).fetchone()[0]
            # Old bookings have no saved prices: the database then uses today's.
            for test_id, price in zip(row[1], row[2] or [None] * len(row[1])):
                connection.execute(
                    "INSERT INTO sample_tests (sample_id, test_id, price) VALUES (%s,%s,%s)",
                    (sample_id, test_id, price))
            connection.execute(
                "INSERT INTO sample_status_history (sample_id, new_status, "
                "changed_by, remarks) VALUES (%s,'Registered',%s,'From appointment.')",
                (sample_id, g.current_user["user_id"]))
            connection.execute(
                "UPDATE appointments SET sample_id=%s WHERE appointment_id=%s",
                (sample_id, key))

        if request.method == "POST":
            save(update)
            return redirect(url_for("appointments"))

        with get_db_connection() as connection:
            rows = connection.execute("""
                SELECT a.appointment_id, p.full_name, p.phone, a.visit_at,
                       (SELECT string_agg(test_name, ', ') FROM tests
                        WHERE test_id = ANY(a.test_ids))
                         || COALESCE(' | ' || (SELECT name FROM doctors d
                                     WHERE d.doctor_id = a.doctor_id), ''),
                       a.total, a.method, a.txn_id, a.payment_status,
                       a.status, a.sample_id
                FROM appointments a JOIN patients p USING (patient_id)
                ORDER BY a.appointment_id DESC
            """).fetchall()
            problems = {}
            for key, visit, ids, doctor in connection.execute(
                    "SELECT appointment_id, visit_at, test_ids, doctor_id "
                    "FROM appointments WHERE status <> 'Cancelled' "
                    "AND sample_id IS NULL AND visit_at > %s",
                    (clock.now(),)).fetchall():
                try:
                    check_visit(connection, visit, ids, doctor)
                except ValueError as error:
                    problems[key] = str(error)
            proofs = {r[0] for r in connection.execute(
                "SELECT appointment_id FROM payment_proofs").fetchall()}
        return render_template("appointments.html", rows=rows, problems=problems,
                               proofs=proofs)

    @app.route("/appointments/<int:appointment_id>/proof")
    def payment_proof(appointment_id):
        with get_db_connection() as connection:
            row = connection.execute(
                "SELECT kind, image FROM payment_proofs WHERE appointment_id = %s",
                (appointment_id,)).fetchone()
        if not row:
            abort(404)
        return Response(bytes(row[1]), mimetype=row[0], headers={
            "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
