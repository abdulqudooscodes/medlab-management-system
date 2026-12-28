from flask import (
    render_template,
    request,
    redirect,
    url_for,
    flash,
    send_file,
    g,
    abort,
)
import clock
from db import get_db_connection
from settings import load as lab_settings
from uuid import uuid4
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A5
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from core import app


# =========================================
# END TEST MANAGEMENT
# =========================================

# =========================================
# SAMPLE REGISTRATION
# =========================================

SPECIMENS = ("Blood", "Urine", "Serum", "Plasma", "Stool", "Other")


def validate_sample_form():

    patient_input = request.form.get("patient_id", "").strip()
    specimen_type = request.form.get("specimen_type", "").strip()
    notes = request.form.get("notes", "").strip()
    selected_tests = request.form.getlist("test_ids")

    if not (patient_input.isdecimal() and len(patient_input) <= 9):
        return None, "Please select a valid patient."

    patient_id = int(patient_input)

    if patient_id <= 0:
        return None, "Invalid patient selection."

    if not specimen_type:
        return None, "Specimen type is required."

    if specimen_type not in SPECIMENS:
        return None, "Please select a valid specimen type."

    if len(specimen_type) > 50:
        return None, "Specimen type cannot exceed 50 characters."

    if any(ord(char) < 32 for char in specimen_type):
        return None, "Specimen type contains invalid characters."

    if len(notes) > 5000:
        return None, "Sample notes cannot exceed 5000 characters."

    if any(
        ord(char) < 32 and char not in "\n\r\t"
        for char in notes
    ):
        return None, "Sample notes contain invalid characters."

    if not selected_tests:
        return None, "Please select at least one laboratory test."

    test_ids = []

    for selected_id in selected_tests:

        if not (selected_id.strip().isdecimal() and len(selected_id.strip()) <= 9):
            return None, "Invalid laboratory test selection."

        test_id = int(selected_id)

        if test_id <= 0:
            return None, "Invalid laboratory test selection."

        test_ids.append(test_id)

    if len(test_ids) != len(set(test_ids)):
        return None, "Duplicate laboratory tests are not allowed."

    return {
        "patient_id": patient_id,
        "specimen_type": specimen_type,
        "notes": notes or None,
        "test_ids": test_ids
    }, None


@app.route("/samples", methods=["GET", "POST"])
def sample_management():

    if request.method == "POST":

        sample_data, error = validate_sample_form()

        if error:
            flash(error, "error")
            return redirect(url_for("sample_management"))

        new_sample_id = None
        sample_code = (
            f"LAB-{clock.now().strftime('%Y%m%d')}-"
            f"{uuid4().hex[:10].upper()}"
        )

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    cursor.execute("""
                        SELECT patient_id
                        FROM patients
                        WHERE patient_id = %s
                    """, (sample_data["patient_id"],))

                    if cursor.fetchone() is None:
                        raise ValueError(
                            "Selected patient does not exist."
                        )

                    cursor.execute("""
                        SELECT test_id
                        FROM tests
                        WHERE test_id = ANY(%s)
                        AND is_active = TRUE
                    """, (sample_data["test_ids"],))

                    available_tests = {
                        row[0] for row in cursor.fetchall()
                    }

                    if available_tests != set(sample_data["test_ids"]):
                        raise ValueError(
                            "One or more selected tests are unavailable."
                        )

                    cursor.execute("""
                        INSERT INTO samples (
                            sample_code,
                            patient_id,
                            specimen_type,
                            notes
                        )
                        VALUES (%s, %s, %s, %s)
                        RETURNING sample_id
                    """, (
                        sample_code,
                        sample_data["patient_id"],
                        sample_data["specimen_type"],
                        sample_data["notes"]
                    ))

                    sample_id = cursor.fetchone()[0]
                    new_sample_id = sample_id

                    for test_id in sample_data["test_ids"]:

                        cursor.execute("""
                            INSERT INTO sample_tests (
                                sample_id,
                                test_id
                            )
                            VALUES (%s, %s)
                        """, (sample_id, test_id))

                    cursor.execute("""
                        INSERT INTO sample_status_history (
                            sample_id,
                            old_status,
                            new_status,
                            changed_by,
                            remarks
                        )
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        sample_id,
                        None,
                        "Registered",
                        g.current_user["user_id"],
                        "Sample registered in laboratory system."
                    ))

            flash(
                f"Sample registered successfully! Code: {sample_code}",
                "success"
            )

        except ValueError as error:

            new_sample_id = None
            flash(str(error), "error")

        except Exception as error:

            new_sample_id = None
            app.logger.exception("Sample registration failed.")

            if getattr(error, "sqlstate", None) == "23505":
                flash(
                    "A duplicate sample or test record was detected.",
                    "error"
                )
            else:
                flash(
                    "Unable to register sample. Please try again.",
                    "error"
                )

        return redirect(url_for("sample_management", receipt=new_sample_id))

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT patient_id, full_name
                    FROM patients
                    ORDER BY full_name
                """)

                patients_list = cursor.fetchall()

                cursor.execute("""
                    SELECT test_id, test_code, test_name, price
                    FROM tests
                    WHERE is_active = TRUE
                    ORDER BY test_name
                """)

                tests_list = cursor.fetchall()

                cursor.execute("""
                    SELECT
                        s.sample_id,
                        s.sample_code,
                        p.full_name,
                        s.specimen_type,
                        s.current_status,
                        s.collection_date
                    FROM samples s
                    INNER JOIN patients p
                        ON s.patient_id = p.patient_id
                    ORDER BY s.sample_id DESC
                """)

                samples_list = cursor.fetchall()

        return render_template(
            "samples.html",
            patients=patients_list,
            tests=tests_list,
            samples=samples_list
        )

    except Exception:

        app.logger.exception(
            "Unable to load Sample Management page."
        )

        flash(
            "Unable to load sample management. Please try again.",
            "error"
        )

        return redirect(url_for("home"))


@app.route("/samples/<int:sample_id>/receipt")
def sample_receipt(sample_id):

    with get_db_connection() as connection:
        sample = connection.execute("""
            SELECT s.sample_code, s.collection_date, p.patient_id,
                   p.full_name, p.phone
            FROM samples s JOIN patients p USING (patient_id)
            WHERE s.sample_id = %s
        """, (sample_id,)).fetchone()
        tests = connection.execute("""
            SELECT t.test_name, st.price
            FROM sample_tests st JOIN tests t USING (test_id)
            WHERE st.sample_id = %s AND st.test_status <> 'Cancelled'
            ORDER BY t.test_name
        """, (sample_id,)).fetchall()

    if not sample:
        abort(404)

    with get_db_connection() as connection:
        advance = connection.execute(
            "SELECT total, method FROM appointments "
            "WHERE sample_id = %s AND payment_status = 'Paid'",
            (sample_id,)).fetchone()

    code, collected, patient_id, name, phone = sample
    text = getSampleStyleSheet()
    grid = TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#cddbd7")),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
    ])
    rows = [["Test", "Price (PKR)"]]
    rows += [[Paragraph(escape(t), text["Normal"]), f"{price:,.2f}"]
             for t, price in tests]
    rows.append(["Total", f"{sum(price for _, price in tests):,.2f}"])
    table = Table(rows, colWidths=[260, 90], repeatRows=1)
    table.setStyle(grid)

    info = "<br/>".join([
        f"Sample: {escape(code)}",
        f"Date: {collected:%d %b %Y, %I:%M %p}",
        f"Patient: {escape(name)} (ID {patient_id})",
        f"Phone: {escape(phone or '-')}",
    ])
    lab = lab_settings()
    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=A5, title=f"Receipt {code}").build([
        Paragraph(escape(lab["lab_name"]), text["Title"]),
        Paragraph(escape(f'{lab["address"]} {lab["phone"]}'), text["Normal"]),
        Paragraph("Sample Receipt", text["Heading2"]),
        Paragraph(info, text["Normal"]),
        Spacer(1, 14),
        table,
    ] + ([Paragraph(f"Paid in advance: PKR {advance[0]:,.2f} ({advance[1]})",
                    text["Normal"]),
            Paragraph(f"Balance: PKR {sum(x for _, x in tests) - advance[0]:,.2f}",
                      text["Normal"])] if advance else [])
      + [Spacer(1, 10), Paragraph(escape(lab["receipt_note"]), text["Normal"])])
    buffer.seek(0)
    return send_file(buffer, mimetype="application/pdf",
                     as_attachment=True, download_name=f"receipt-{code}.pdf")


# =========================================
# END SAMPLE REGISTRATION
# =========================================


# =========================================
# SAMPLE STATUS
# =========================================

def sync_sample_status(cursor, sample_id, user_id, remarks):
    """Move a received sample forward to match its tests and results."""
    cursor.execute(
        "SELECT current_status FROM samples WHERE sample_id = %s FOR UPDATE",
        (sample_id,)
    )
    old_status = cursor.fetchone()[0]

    if old_status not in (
        "Received at Laboratory", "Under Testing", "Testing Completed"
    ):
        return

    cursor.execute("""
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE st.test_status = 'Completed'),
            COUNT(*) FILTER (WHERE st.test_status = 'In Progress'),
            COUNT(tr.verified_at)
        FROM sample_tests st
        LEFT JOIN test_results tr ON tr.sample_test_id = st.sample_test_id
        WHERE st.sample_id = %s
          AND st.test_status <> 'Cancelled'
    """, (sample_id,))
    active, completed, running, verified = cursor.fetchone()

    if not active and old_status != "Received at Laboratory":
        # Every test was cancelled. No new test can be added at this stage.
        new_status = "Cancelled"
    elif active and completed == active:
        new_status = "Report Ready" if verified == active else "Testing Completed"
    elif running:
        new_status = "Under Testing"
    else:
        return

    if new_status == old_status:
        return

    cursor.execute(
        "UPDATE samples SET current_status = %s WHERE sample_id = %s",
        (new_status, sample_id)
    )
    if new_status == "Report Ready":
        g.ready_sample = sample_id
    cursor.execute("""
        INSERT INTO sample_status_history
            (sample_id, old_status, new_status, changed_by, remarks)
        VALUES (%s, %s, %s, %s, %s)
    """, (sample_id, old_status, new_status, user_id, remarks))


@app.route("/samples/status/<int:sample_id>", methods=["GET", "POST"])
def sample_status(sample_id):

    allowed_statuses = [
        "Registered",
        "Collected",
        "Received at Laboratory",
        "Under Testing",
        "Testing Completed",
        "Report Ready",
        "Delivered",
        "Rejected",
        "Cancelled"
    ]

    allowed_transitions = {
        "Registered": [
            "Collected",
            "Rejected",
            "Cancelled"
        ],
        "Collected": [
            "Received at Laboratory",
            "Rejected",
            "Cancelled"
        ],
        "Received at Laboratory": [
            "Rejected",
            "Cancelled"
        ],
        "Under Testing": [
            "Rejected",
            "Cancelled"
        ],
        "Testing Completed": [
            "Rejected",
            "Cancelled"
        ],
        "Report Ready": [
            "Delivered",
            "Rejected",
            "Cancelled"
        ],
        "Delivered": [],
        "Rejected": [],
        "Cancelled": []
    }

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                # =====================================
                # UPDATE SAMPLE STATUS
                # =====================================

                if request.method == "POST":

                    new_status = request.form.get(
                        "new_status", ""
                    ).strip()

                    remarks = request.form.get(
                        "remarks", ""
                    ).strip()

                    # Validate status

                    if new_status not in allowed_statuses:

                        flash(
                            "Invalid sample status.",
                            "error"
                        )

                        return redirect(
                            url_for(
                                "sample_status",
                                sample_id=sample_id
                            )
                        )

                    # Validate remarks length

                    if len(remarks) > 2000:

                        flash(
                            "Remarks cannot exceed 2000 characters.",
                            "error"
                        )

                        return redirect(
                            url_for(
                                "sample_status",
                                sample_id=sample_id
                            )
                        )

                    # Block control characters

                    if any(
                        ord(char) < 32
                        and char not in "\n\r\t"
                        for char in remarks
                    ):

                        flash(
                            "Remarks contain invalid characters.",
                            "error"
                        )

                        return redirect(
                            url_for(
                                "sample_status",
                                sample_id=sample_id
                            )
                        )

                    # Require reason for rejection/cancellation

                    if new_status in ["Rejected", "Cancelled"]:

                        if len(remarks) < 5:

                            flash(
                                "Please provide a valid reason "
                                "(at least 5 characters).",
                                "error"
                            )

                            return redirect(
                                url_for(
                                    "sample_status",
                                    sample_id=sample_id
                                )
                            )

                    # Fetch and lock sample row

                    cursor.execute("""
                        SELECT current_status
                        FROM samples
                        WHERE sample_id = %s
                        FOR UPDATE;
                    """, (sample_id,))

                    sample_record = cursor.fetchone()

                    if not sample_record:

                        flash(
                            "Sample not found.",
                            "error"
                        )

                        return redirect(
                            url_for("sample_management")
                        )

                    old_status = sample_record[0]

                    # Prevent duplicate status

                    if old_status == new_status:

                        flash(
                            "Sample already has this status.",
                            "error"
                        )

                        return redirect(
                            url_for(
                                "sample_status",
                                sample_id=sample_id
                            )
                        )

                    # Validate transition

                    if new_status not in allowed_transitions.get(
                        old_status, []
                    ):

                        flash(
                            f"Status cannot be changed from "
                            f"{old_status} to {new_status}.",
                            "error"
                        )

                        return redirect(
                            url_for(
                                "sample_status",
                                sample_id=sample_id
                            )
                        )

                    # Update sample status

                    if new_status == "Received at Laboratory":

                        cursor.execute("""
                            UPDATE samples
                            SET
                                current_status = %s,
                                received_at = COALESCE(
                                    received_at,
                                    CURRENT_TIMESTAMP
                                )
                            WHERE sample_id = %s;
                        """, (
                            new_status,
                            sample_id
                        ))

                    else:

                        cursor.execute("""
                            UPDATE samples
                            SET current_status = %s
                            WHERE sample_id = %s;
                        """, (
                            new_status,
                            sample_id
                        ))

                    # Record status history with authenticated user

                    cursor.execute("""
                        INSERT INTO sample_status_history
                        (
                            sample_id,
                            old_status,
                            new_status,
                            changed_by,
                            remarks
                        )
                        VALUES (%s, %s, %s, %s, %s);
                    """, (
                        sample_id,
                        old_status,
                        new_status,
                        g.current_user["user_id"],
                        remarks or None
                    ))

                    if new_status == "Received at Laboratory":
                        sync_sample_status(
                            cursor, sample_id, g.current_user["user_id"],
                            "Automatically updated after the sample was received."
                        )

                    flash(
                        "Sample status updated successfully!",
                        "success"
                    )

                    return redirect(
                        url_for(
                            "sample_status",
                            sample_id=sample_id
                        )
                    )

                # =====================================
                # FETCH SAMPLE INFORMATION
                # =====================================

                cursor.execute("""
                    SELECT
                        s.sample_id,
                        s.sample_code,
                        p.full_name,
                        s.specimen_type,
                        s.current_status,
                        s.collection_date
                    FROM samples s
                    JOIN patients p
                        ON s.patient_id = p.patient_id
                    WHERE s.sample_id = %s;
                """, (sample_id,))

                sample = cursor.fetchone()

                if not sample:

                    flash(
                        "Sample not found.",
                        "error"
                    )

                    return redirect(
                        url_for("sample_management")
                    )

                # =====================================
                # FETCH STATUS HISTORY
                # =====================================

                cursor.execute("""
                    SELECT
                        old_status,
                        new_status,
                        changed_at,
                        remarks
                    FROM sample_status_history
                    WHERE sample_id = %s
                    ORDER BY changed_at DESC, history_id DESC;
                """, (sample_id,))

                history = cursor.fetchall()

                # =====================================
                # AVAILABLE STATUS OPTIONS
                # =====================================

                available_statuses = allowed_transitions.get(
                    sample[4],
                    []
                )

        return render_template(
            "sample_status.html",
            sample=sample,
            history=history,
            allowed_statuses=available_statuses
        )

    except Exception:

        app.logger.exception(
            "Sample status operation failed for sample ID %s.",
            sample_id
        )

        flash(
            "Unable to process sample status. Please try again.",
            "error"
        )

        return redirect(
            url_for("sample_management")
        )
