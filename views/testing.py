from flask import render_template, request, redirect, url_for, flash, g
from db import get_db_connection
from core import app
from panels import PANELS, pack
from views.samples import sync_sample_status


# =========================================
# LABORATORY TEST ASSIGNMENT
# =========================================

@app.route("/test-assignments", methods=["GET", "POST"])
def test_assignments():

    if request.method == "POST":

        raw_sample_id = request.form.get("sample_id", "").strip()
        selected_tests = request.form.getlist("test_ids")

        # =====================================
        # BASIC VALIDATION
        # =====================================

        if not raw_sample_id or not selected_tests:

            flash(
                "Please select a sample and at least one test.",
                "error"
            )

            return redirect(url_for("test_assignments"))

        try:

            sample_id = int(raw_sample_id)

            if sample_id <= 0 or sample_id > 9223372036854775807:
                raise ValueError

        except (ValueError, OverflowError):

            flash("Invalid sample selection.", "error")

            return redirect(url_for("test_assignments"))

        # =====================================
        # TEST ID VALIDATION
        # =====================================

        test_ids = []

        try:

            for raw_test_id in selected_tests:

                test_id = int(raw_test_id)

                if test_id <= 0 or test_id > 9223372036854775807:
                    raise ValueError

                test_ids.append(test_id)

        except (ValueError, OverflowError):

            flash("Invalid laboratory test selection.", "error")

            return redirect(url_for("test_assignments"))

        # Prevent duplicate IDs in submitted form

        if len(test_ids) != len(set(test_ids)):

            flash(
                "Duplicate test selections are not allowed.",
                "error"
            )

            return redirect(url_for("test_assignments"))

        # =====================================
        # DATABASE TRANSACTION
        # =====================================

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    # Lock sample and verify existence

                    cursor.execute("""
                        SELECT
                            sample_id,
                            current_status
                        FROM samples
                        WHERE sample_id = %s
                        FOR UPDATE;
                    """, (sample_id,))

                    sample = cursor.fetchone()

                    if not sample:

                        flash(
                            "Selected sample does not exist.",
                            "error"
                        )

                        return redirect(url_for("test_assignments"))

                    current_status = sample[1]

                    # Only allow assignments before testing begins

                    assignable_statuses = [
                        "Registered",
                        "Collected",
                        "Received at Laboratory"
                    ]

                    if current_status not in assignable_statuses:

                        flash(
                            "Tests cannot be assigned to a sample "
                            "in its current status.",
                            "error"
                        )

                        return redirect(url_for("test_assignments"))

                    # =================================
                    # VERIFY ALL SELECTED TESTS
                    # =================================

                    for test_id in test_ids:

                        cursor.execute("""
                            SELECT test_id
                            FROM tests
                            WHERE test_id = %s
                              AND is_active = TRUE;
                        """, (test_id,))

                        if not cursor.fetchone():

                            flash(
                                "One or more selected tests are "
                                "invalid or inactive. No assignments "
                                "were created.",
                                "error"
                            )

                            return redirect(
                                url_for("test_assignments")
                            )

                    # =================================
                    # INSERT TEST ASSIGNMENTS
                    # =================================

                    assigned_count = 0

                    for test_id in test_ids:

                        cursor.execute("""
                            INSERT INTO sample_tests
                            (
                                sample_id,
                                test_id
                            )
                            VALUES (%s, %s)
                            ON CONFLICT (sample_id, test_id)
                            DO UPDATE SET
                                test_status = 'Pending',
                                started_at = NULL,
                                completed_at = NULL,
                                price = (SELECT price FROM tests
                                         WHERE test_id = EXCLUDED.test_id)
                            WHERE sample_tests.test_status = 'Cancelled';
                        """, (
                            sample_id,
                            test_id
                        ))

                        assigned_count += cursor.rowcount

            # =====================================
            # SUCCESS RESPONSE
            # =====================================

            if assigned_count > 0:

                flash(
                    f"{assigned_count} laboratory test(s) "
                    "assigned successfully!",
                    "success"
                )

            else:

                flash(
                    "All selected tests were already assigned "
                    "to this sample.",
                    "error"
                )

        except Exception:

            app.logger.exception(
                "Test assignment failed for sample ID %s.",
                sample_id
            )

            flash(
                "Unable to assign laboratory tests. "
                "Please try again.",
                "error"
            )

        return redirect(url_for("test_assignments"))

    # =========================================
    # DISPLAY TEST ASSIGNMENTS
    # =========================================

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                # Fetch samples

                cursor.execute("""
                    SELECT
                        s.sample_id,
                        s.sample_code,
                        p.full_name,
                        s.specimen_type,
                        s.current_status
                    FROM samples s
                    JOIN patients p
                        ON s.patient_id = p.patient_id
                    ORDER BY s.sample_id DESC;
                """)

                samples = cursor.fetchall()

                # Fetch active tests

                cursor.execute("""
                    SELECT
                        test_id,
                        test_code,
                        test_name,
                        price
                    FROM tests
                    WHERE is_active = TRUE
                    ORDER BY test_name;
                """)

                tests = cursor.fetchall()

                # Fetch existing assignments

                cursor.execute("""
                    SELECT
                        st.sample_test_id,
                        s.sample_code,
                        p.full_name,
                        t.test_name,
                        st.test_status,
                        st.started_at,
                        st.completed_at
                    FROM sample_tests st
                    JOIN samples s
                        ON st.sample_id = s.sample_id
                    JOIN patients p
                        ON s.patient_id = p.patient_id
                    JOIN tests t
                        ON st.test_id = t.test_id
                    ORDER BY st.sample_test_id DESC;
                """)

                assignments = cursor.fetchall()

        return render_template(
            "test_assignments.html",
            samples=samples,
            tests=tests,
            assignments=assignments
        )

    except Exception:

        app.logger.exception(
            "Unable to load laboratory test assignments."
        )

        flash(
            "Unable to load test assignments. Please try again.",
            "error"
        )

        return redirect(url_for("home"))

# =========================================
# TEST PROCESSING AND STATUS MANAGEMENT
# =========================================

@app.route("/test-processing", methods=["GET", "POST"])
def test_processing():

    allowed_statuses = [
        "Pending",
        "In Progress",
        "Completed",
        "Cancelled"
    ]

    allowed_transitions = {
        "Pending": [
            "In Progress",
            "Cancelled"
        ],
        "In Progress": [
            "Completed",
            "Cancelled"
        ],
        "Completed": [],
        "Cancelled": []
    }

    if request.method == "POST":

        raw_assignment_id = request.form.get(
            "sample_test_id", ""
        ).strip()

        new_status = request.form.get(
            "test_status", ""
        ).strip()

        # =====================================
        # INPUT VALIDATION
        # =====================================

        try:

            sample_test_id = int(raw_assignment_id)

            if (
                sample_test_id <= 0
                or sample_test_id > 9223372036854775807
            ):
                raise ValueError

        except (ValueError, OverflowError):

            flash(
                "Invalid test assignment selected.",
                "error"
            )

            return redirect(url_for("test_processing"))

        if new_status not in allowed_statuses:

            flash(
                "Invalid test processing status.",
                "error"
            )

            return redirect(url_for("test_processing"))

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    # =================================
                    # FETCH AND LOCK TEST ASSIGNMENT
                    # =================================

                    cursor.execute("""
                        SELECT
                            sample_id,
                            test_status
                        FROM sample_tests
                        WHERE sample_test_id = %s
                        FOR UPDATE;
                    """, (sample_test_id,))

                    assignment = cursor.fetchone()

                    if not assignment:

                        flash(
                            "Test assignment not found.",
                            "error"
                        )

                        return redirect(
                            url_for("test_processing")
                        )

                    sample_id = assignment[0]
                    old_test_status = assignment[1]

                    # =================================
                    # LOCK RELATED SAMPLE
                    # =================================

                    cursor.execute("""
                        SELECT current_status
                        FROM samples
                        WHERE sample_id = %s
                        FOR UPDATE;
                    """, (sample_id,))

                    sample = cursor.fetchone()

                    if not sample:

                        flash(
                            "Related sample could not be found.",
                            "error"
                        )

                        return redirect(
                            url_for("test_processing")
                        )

                    old_sample_status = sample[0]

                    # =================================
                    # PREVENT PROCESSING TERMINAL SAMPLE
                    # =================================

                    if old_sample_status in [
                        "Delivered",
                        "Rejected",
                        "Cancelled",
                        "Report Ready"
                    ]:

                        flash(
                            "Tests cannot be modified because "
                            "the sample is in a terminal or "
                            "finalized status.",
                            "error"
                        )

                        return redirect(
                            url_for("test_processing")
                        )

                    if (
                        new_status in ["In Progress", "Completed"]
                        and old_sample_status in ["Registered", "Collected"]
                    ):

                        flash(
                            "Mark the sample as Received at Laboratory "
                            "before testing.",
                            "error"
                        )

                        return redirect(
                            url_for("test_processing")
                        )

                    # =================================
                    # PREVENT INVALID TRANSITIONS
                    # =================================

                    if old_test_status == new_status:

                        flash(
                            "Test already has this status.",
                            "error"
                        )

                        return redirect(
                            url_for("test_processing")
                        )

                    if new_status not in allowed_transitions.get(
                        old_test_status, []
                    ):

                        flash(
                            f"Test status cannot change from "
                            f"{old_test_status} to {new_status}.",
                            "error"
                        )

                        return redirect(
                            url_for("test_processing")
                        )

                    # =================================
                    # PREVENT CANCELLING TEST WITH RESULT
                    # =================================

                    if new_status == "Cancelled":

                        cursor.execute("""
                            SELECT result_id
                            FROM test_results
                            WHERE sample_test_id = %s;
                        """, (sample_test_id,))

                        existing_result = cursor.fetchone()

                        if existing_result:

                            flash(
                                "A test with an existing result "
                                "cannot be cancelled.",
                                "error"
                            )

                            return redirect(
                                url_for("test_processing")
                            )

                    # =================================
                    # UPDATE TEST STATUS AND TIMESTAMPS
                    # =================================

                    cursor.execute("""
                        UPDATE sample_tests
                        SET
                            test_status = %s,

                            started_at = CASE
                                WHEN %s = 'In Progress'
                                THEN COALESCE(
                                    started_at,
                                    CURRENT_TIMESTAMP
                                )
                                ELSE started_at
                            END,

                            completed_at = CASE
                                WHEN %s = 'Completed'
                                THEN CURRENT_TIMESTAMP
                                ELSE NULL
                            END

                        WHERE sample_test_id = %s;
                    """, (
                        new_status,
                        new_status,
                        new_status,
                        sample_test_id
                    ))

                    sync_sample_status(
                        cursor, sample_id, g.current_user["user_id"],
                        "Automatically updated through Test Processing."
                    )

                    flash(
                        "Test status and sample progress "
                        "updated successfully!",
                        "success"
                    )

            return redirect(
                url_for("test_processing")
            )

        except Exception:

            app.logger.exception(
                "Test processing failed for assignment ID %s.",
                sample_test_id
            )

            flash(
                "Unable to update test processing status. "
                "Please try again.",
                "error"
            )

            return redirect(
                url_for("test_processing")
            )

    # =========================================
    # DISPLAY TEST ASSIGNMENTS
    # =========================================

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        st.sample_test_id,
                        s.sample_code,
                        p.full_name,
                        t.test_name,
                        st.test_status,
                        st.started_at,
                        st.completed_at

                    FROM sample_tests st

                    JOIN samples s
                        ON st.sample_id = s.sample_id

                    JOIN patients p
                        ON s.patient_id = p.patient_id

                    JOIN tests t
                        ON st.test_id = t.test_id

                    ORDER BY st.sample_test_id DESC;
                """)

                assignments = cursor.fetchall()

        return render_template(
            "test_processing.html",
            assignments=assignments,
            allowed_statuses=allowed_statuses
        )

    except Exception:

        app.logger.exception(
            "Unable to load test processing records."
        )

        flash(
            "Unable to load test processing records.",
            "error"
        )

        return redirect(url_for("home"))

# =========================================
# TEST RESULTS ENTRY
# =========================================

@app.route("/test-results", methods=["GET", "POST"])
def test_results():

    if request.method == "POST":

        # =====================================
        # RECEIVE FORM DATA
        # =====================================

        raw_sample_test_id = request.form.get(
            "sample_test_id", ""
        ).strip()

        result_value = request.form.get(
            "result_value", ""
        ).strip()

        unit = request.form.get(
            "unit", ""
        ).strip()

        reference_range = request.form.get(
            "reference_range", ""
        ).strip()

        remarks = request.form.get(
            "remarks", ""
        ).strip()

        # =====================================
        # VALIDATE ASSIGNMENT ID
        # =====================================

        try:

            sample_test_id = int(raw_sample_test_id)

            if (
                sample_test_id <= 0
                or sample_test_id > 9223372036854775807
            ):
                raise ValueError

        except (ValueError, OverflowError):

            flash(
                "Invalid test assignment selected.",
                "error"
            )

            return redirect(url_for("test_results"))

        panel = request.form.get("panel", "")
        if panel in PANELS:
            result_value = pack(panel, request.form.getlist("pv"),
                                request.form.getlist("pr"))
            unit = reference_range = ""

        # =====================================
        # VALIDATE RESULT VALUE
        # =====================================

        if not result_value:

            flash(
                "Please enter a laboratory test result.",
                "error"
            )

            return redirect(url_for("test_results"))

        if len(result_value) > (1500 if panel in PANELS else 500):

            flash(
                "Result value cannot exceed 500 characters.",
                "error"
            )

            return redirect(url_for("test_results"))

        # =====================================
        # VALIDATE FIELD LENGTHS
        # =====================================

        if len(unit) > 40:

            flash(
                "Unit cannot exceed 40 characters.",
                "error"
            )

            return redirect(url_for("test_results"))

        if len(reference_range) > 80:

            flash(
                "Reference range cannot exceed 80 characters.",
                "error"
            )

            return redirect(url_for("test_results"))

        if len(remarks) > 2000:

            flash(
                "Remarks cannot exceed 2000 characters.",
                "error"
            )

            return redirect(url_for("test_results"))

        # =====================================
        # PREVENT CONTROL CHARACTERS
        # =====================================

        fields_to_validate = {
            "Result value": result_value,
            "Unit": unit,
            "Reference range": reference_range,
            "Remarks": remarks
        }

        for field_name, field_value in fields_to_validate.items():

            if any(
                ord(character) < 32
                and character not in "\n\r\t"
                for character in field_value
            ):

                flash(
                    f"Invalid characters in {field_name}.",
                    "error"
                )

                return redirect(url_for("test_results"))

        # =====================================
        # SAVE RESULT
        # =====================================

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    # Lock test assignment

                    cursor.execute("""
                        SELECT
                            sample_id,
                            test_status
                        FROM sample_tests
                        WHERE sample_test_id = %s
                        FOR UPDATE;
                    """, (sample_test_id,))

                    assignment = cursor.fetchone()

                    if not assignment:

                        flash(
                            "Test assignment does not exist.",
                            "error"
                        )

                        return redirect(url_for("test_results"))

                    sample_id = assignment[0]
                    test_status = assignment[1]

                    # Only completed tests can receive results

                    if test_status != "Completed":

                        flash(
                            "Results can only be entered "
                            "for completed tests.",
                            "error"
                        )

                        return redirect(url_for("test_results"))

                    # Lock related sample

                    cursor.execute("""
                        SELECT current_status
                        FROM samples
                        WHERE sample_id = %s
                        FOR UPDATE;
                    """, (sample_id,))

                    sample = cursor.fetchone()

                    if not sample:

                        flash(
                            "Related sample could not be found.",
                            "error"
                        )

                        return redirect(url_for("test_results"))

                    sample_status = sample[0]

                    # Prevent results for finalized samples

                    if sample_status in [
                        "Delivered",
                        "Rejected",
                        "Cancelled",
                        "Report Ready"
                    ]:

                        flash(
                            "Results cannot be entered because "
                            "the sample is finalized.",
                            "error"
                        )

                        return redirect(url_for("test_results"))

                    # Prevent duplicate result entry

                    cursor.execute("""
                        SELECT result_id, verified_at
                        FROM test_results
                        WHERE sample_test_id = %s;
                    """, (sample_test_id,))

                    existing_result = cursor.fetchone()

                    if existing_result:

                        if existing_result[1] is not None:

                            flash(
                                "This test result has already "
                                "been verified and cannot be "
                                "replaced.",
                                "error"
                            )

                        else:

                            flash(
                                "A result already exists for "
                                "this test assignment.",
                                "error"
                            )

                        return redirect(url_for("test_results"))

                   # Insert result with authenticated user ID

                    current_user_id = g.current_user.get("user_id")

                    if not isinstance(current_user_id, int):
                        raise RuntimeError(
                            "Authenticated user ID is missing or invalid."
                        )

                    cursor.execute("""
                        INSERT INTO test_results
                        (
                            sample_test_id,
                            result_value,
                            unit,
                            reference_range,
                            remarks,
                            entered_by,
                            entered_at
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s,
                            CURRENT_TIMESTAMP
                        )
                        RETURNING result_id, entered_by;
                    """, (
                        sample_test_id,
                        result_value,
                        unit or None,
                        reference_range or None,
                        remarks or None,
                        current_user_id
                    ))

                    inserted_result = cursor.fetchone()

                    if inserted_result[1] != current_user_id:
                        raise RuntimeError(
                            "Database returned an unexpected entered_by value."
                        )

            flash(
                "Laboratory test result saved successfully!",
                "success"
            )

            return redirect(url_for("test_results"))

        except Exception:

            app.logger.exception(
                "Test result entry failed for assignment ID %s.",
                sample_test_id
            )

            flash(
                "Unable to save the test result. "
                "Please try again.",
                "error"
            )

            return redirect(url_for("test_results"))

    # =========================================
    # DISPLAY COMPLETED TESTS
    # AWAITING RESULTS
    # =========================================

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        st.sample_test_id,
                        s.sample_code,
                        p.full_name,
                        t.test_name,
                        t.unit,
                        CASE WHEN t.ref_child <> ''
                                  AND date_part('year', age(p.date_of_birth)) < t.child_age THEN t.ref_child
                             WHEN p.gender = 'Male' THEN t.ref_male
                             WHEN p.gender = 'Female' THEN t.ref_female
                             WHEN t.ref_male = t.ref_female THEN t.ref_male END,
                        t.test_code

                    FROM sample_tests st

                    JOIN samples s
                        ON st.sample_id = s.sample_id

                    JOIN patients p
                        ON s.patient_id = p.patient_id

                    JOIN tests t
                        ON st.test_id = t.test_id

                    WHERE st.test_status = 'Completed'

                    AND s.current_status NOT IN (
                        'Delivered',
                        'Rejected',
                        'Cancelled',
                        'Report Ready'
                    )

                    AND NOT EXISTS (
                        SELECT 1
                        FROM test_results tr
                        WHERE tr.sample_test_id = st.sample_test_id
                    )

                    ORDER BY st.sample_test_id DESC;
                """)

                completed_tests = cursor.fetchall()

        return render_template(
            "test_results.html",
            completed_tests=completed_tests,
            panels=PANELS
        )

    except Exception:

        app.logger.exception(
            "Unable to load completed tests awaiting results."
        )

        flash(
            "Unable to load laboratory test results.",
            "error"
        )

        return redirect(url_for("home"))

# =========================================
# SAMPLE TRACKING MODULE
# =========================================

@app.route("/sample-tracking")
def sample_tracking():

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        s.sample_id,
                        s.sample_code,
                        p.full_name,
                        s.specimen_type,
                        s.current_status,
                        s.collection_date,

                        COUNT(st.sample_test_id)
                        FILTER (
                            WHERE st.test_status != 'Cancelled'
                        ) AS total_tests,

                        COUNT(st.sample_test_id)
                        FILTER (
                            WHERE st.test_status = 'Completed'
                        ) AS completed_tests,

                        COUNT(st.sample_test_id)
                        FILTER (
                            WHERE st.test_status = 'In Progress'
                        ) AS in_progress_tests,

                        COUNT(st.sample_test_id)
                        FILTER (
                            WHERE st.test_status = 'Pending'
                        ) AS pending_tests,

                        COUNT(st.sample_test_id)
                        FILTER (
                            WHERE st.test_status = 'Cancelled'
                        ) AS cancelled_tests

                    FROM samples s

                    JOIN patients p
                        ON s.patient_id = p.patient_id

                    LEFT JOIN sample_tests st
                        ON s.sample_id = st.sample_id

                    GROUP BY
                        s.sample_id,
                        s.sample_code,
                        p.full_name,
                        s.specimen_type,
                        s.current_status,
                        s.collection_date

                    ORDER BY s.sample_id DESC;
                """)

                samples = cursor.fetchall()

        return render_template(
            "sample_tracking.html",
            samples=samples
        )

    except Exception:

        app.logger.exception(
            "Unable to load sample tracking records."
        )

        flash(
            "Unable to load sample tracking records.",
            "error"
        )

        return redirect(url_for("home"))
