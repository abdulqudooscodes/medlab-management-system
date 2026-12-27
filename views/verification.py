from flask import render_template, request, redirect, url_for, flash, g
from db import get_db_connection
from core import app
from flags import result_flag
from panels import readable
from settings import load as lab_settings
from views.samples import sync_sample_status


# =========================================
# RESULT VERIFICATION MODULE
# =========================================

@app.route("/result-verification", methods=["GET", "POST"])
def result_verification():

    if request.method == "POST":

        raw_result_id = request.form.get(
            "result_id", ""
        ).strip()

        # =====================================
        # VALIDATE RESULT ID
        # =====================================

        try:

            result_id = int(raw_result_id)

            if (
                result_id <= 0
                or result_id > 9223372036854775807
            ):
                raise ValueError

        except (ValueError, OverflowError):

            flash(
                "Invalid laboratory result selected.",
                "error"
            )

            return redirect(url_for("result_verification"))

        # Verifier identity comes from authenticated session.
        verifier_id = g.current_user["user_id"]

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    # =================================
                    # LOCK RESULT AND FETCH ASSIGNMENT
                    # =================================

                    cursor.execute("""
                        SELECT
                            tr.sample_test_id,
                            tr.verified_at,
                            st.sample_id,
                            st.test_status

                        FROM test_results tr

                        JOIN sample_tests st
                            ON tr.sample_test_id = st.sample_test_id

                        WHERE tr.result_id = %s

                        FOR UPDATE OF tr, st;
                    """, (result_id,))

                    result_data = cursor.fetchone()

                    if not result_data:

                        flash(
                            "Laboratory result not found.",
                            "error"
                        )

                        return redirect(
                            url_for("result_verification")
                        )

                    verified_at = result_data[1]
                    sample_id = result_data[2]
                    test_status = result_data[3]

                    if lab_settings()["two_person"] == "1":
                        cursor.execute(
                            "SELECT entered_by FROM test_results WHERE result_id = %s",
                            (result_id,))
                        if cursor.fetchone()[0] == verifier_id:
                            flash("Another user must verify a result that you entered.",
                                  "error")
                            return redirect(url_for("result_verification"))

                    # =================================
                    # PREVENT RE-VERIFICATION
                    # =================================

                    if verified_at is not None:

                        flash(
                            "This result has already been verified.",
                            "error"
                        )

                        return redirect(
                            url_for("result_verification")
                        )

                    # =================================
                    # ONLY COMPLETED TESTS CAN BE VERIFIED
                    # =================================

                    if test_status != "Completed":

                        flash(
                            "Only completed laboratory tests "
                            "can be verified.",
                            "error"
                        )

                        return redirect(
                            url_for("result_verification")
                        )

                    # =================================
                    # LOCK RELATED SAMPLE
                    # =================================

                    cursor.execute("""
                        SELECT current_status
                        FROM samples
                        WHERE sample_id = %s
                        FOR UPDATE;
                    """, (sample_id,))

                    sample_data = cursor.fetchone()

                    if not sample_data:

                        flash(
                            "Related sample not found.",
                            "error"
                        )

                        return redirect(
                            url_for("result_verification")
                        )

                    old_status = sample_data[0]

                    # =================================
                    # PREVENT FINALIZED SAMPLE VERIFICATION
                    # =================================

                    if old_status in [
                        "Delivered",
                        "Rejected",
                        "Cancelled"
                    ]:

                        flash(
                            "Results cannot be verified because "
                            "the sample is finalized.",
                            "error"
                        )

                        return redirect(
                            url_for("result_verification")
                        )

                    # =================================
                    # VERIFY RESULT
                    # =================================

                    cursor.execute("""
                        UPDATE test_results

                        SET
                            verified_by = %s,
                            verified_at = CURRENT_TIMESTAMP

                        WHERE result_id = %s
                        AND verified_at IS NULL;
                    """, (
                        verifier_id,
                        result_id
                    ))

                    if cursor.rowcount != 1:

                        flash(
                            "Result could not be verified. "
                            "It may already have been processed.",
                            "error"
                        )

                        return redirect(
                            url_for("result_verification")
                        )

                    sync_sample_status(
                        cursor, sample_id, verifier_id,
                        "Automatically updated after result verification."
                    )

                    flash(
                        "Laboratory result verified successfully!",
                        "success"
                    )

            return redirect(
                url_for("result_verification")
            )

        except Exception:

            app.logger.exception(
                "Result verification failed for result ID %s.",
                result_id
            )

            flash(
                "Unable to verify the laboratory result. "
                "Please try again.",
                "error"
            )

            return redirect(
                url_for("result_verification")
            )

    # =========================================
    # DISPLAY PENDING RESULTS
    # =========================================

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        tr.result_id,
                        s.sample_code,
                        p.full_name,
                        t.test_name,
                        tr.result_value,
                        tr.unit,
                        tr.reference_range,
                        tr.remarks,
                        tr.entered_at,
                        p.gender,
                        date_part('year', age(p.date_of_birth))::int
                    FROM test_results tr

                    JOIN sample_tests st
                        ON tr.sample_test_id = st.sample_test_id

                    JOIN samples s
                        ON st.sample_id = s.sample_id

                    JOIN patients p
                        ON s.patient_id = p.patient_id

                    JOIN tests t
                        ON st.test_id = t.test_id

                    WHERE tr.verified_at IS NULL
                    AND st.test_status = 'Completed'

                    AND s.current_status NOT IN (
                        'Delivered',
                        'Rejected',
                        'Cancelled'
                    )

                    ORDER BY tr.entered_at DESC;
                """)

                pending_results = []
                for row in cursor.fetchall():
                    row = list(row)
                    gender, age = row[9], row[10]
                    flag = result_flag(row[4], row[6], gender)
                    about = ", ".join(x for x in (
                        gender, f"{age} years" if age is not None else None) if x)
                    if about:
                        row[2] = f"{row[2]} ({about})"
                    row[4] = readable(row[4], gender)
                    if flag and flag != "CHECK":
                        row[4] = f"{row[4]} [{flag}]"
                    pending_results.append(row)

        return render_template(
            "result_verification.html",
            pending_results=pending_results
        )

    except Exception:

        app.logger.exception(
            "Unable to load pending result verification records."
        )

        flash(
            "Unable to load pending result verification records.",
            "error"
        )

        return redirect(url_for("home"))

# =========================================
# RESULT CORRECTION (ADMIN ONLY)
# =========================================

@app.route("/results/reject", methods=["POST"])
def reject_result():
    """Archive a wrong result so that it can be entered again."""
    result_id = request.form.get("result_id", "").strip()
    reason = request.form.get("reason", "").strip()
    back = "reports" if request.form.get("from") == "reports" else "result_verification"

    if not (result_id.isdecimal() and len(result_id) <= 9):
        flash("Invalid laboratory result selected.", "error")
        return redirect(url_for(back))

    if not 5 <= len(reason) <= 500:
        flash("Please give a reason (5 to 500 characters).", "error")
        return redirect(url_for(back))

    try:
        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT s.sample_id, s.current_status
                    FROM test_results tr
                    JOIN sample_tests st ON st.sample_test_id = tr.sample_test_id
                    JOIN samples s ON s.sample_id = st.sample_id
                    WHERE tr.result_id = %s
                    FOR UPDATE
                """, (int(result_id),))
                found = cursor.fetchone()

                if not found:
                    flash("Laboratory result not found.", "error")
                    return redirect(url_for(back))

                sample_id, status = found

                if status in ("Rejected", "Cancelled"):
                    flash(f"A result of a {status} sample cannot be changed.", "error")
                    return redirect(url_for(back))

                cursor.execute("""
                    INSERT INTO result_corrections (
                        sample_test_id, result_value, unit, reference_range,
                        remarks, entered_by, entered_at, verified_by,
                        verified_at, reason, rejected_by
                    )
                    SELECT sample_test_id, result_value, unit, reference_range,
                           remarks, entered_by, entered_at, verified_by,
                           verified_at, %s, %s
                    FROM test_results
                    WHERE result_id = %s
                """, (reason, g.current_user["user_id"], int(result_id)))
                cursor.execute(
                    "DELETE FROM test_results WHERE result_id = %s",
                    (int(result_id),)
                )

                if status in ("Report Ready", "Delivered"):
                    cursor.execute(
                        "UPDATE samples SET current_status = 'Testing Completed' "
                        "WHERE sample_id = %s",
                        (sample_id,)
                    )
                    cursor.execute("""
                        INSERT INTO sample_status_history
                            (sample_id, old_status, new_status, changed_by, remarks)
                        VALUES (%s, %s, 'Testing Completed', %s, %s)
                    """, (sample_id, status, g.current_user["user_id"],
                          f"Result sent back: {reason}"))

        flash("Result sent back. Enter the correct value in Test Results.", "success")

    except Exception:
        app.logger.exception("Unable to send back result %s.", result_id)
        flash("Unable to send the result back.", "error")

    return redirect(url_for(back))
