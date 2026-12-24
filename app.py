from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    send_file,
    session,
    g,
    abort
)

from psycopg import cursor

from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.exceptions import HTTPException

from flask_wtf.csrf import CSRFProtect, CSRFError

from db import get_db_connection
from config import Config

from datetime import datetime
from uuid import uuid4

# =========================================
# PDF GENERATION IMPORTS
# =========================================

import os
import re
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors

from reportlab.lib.styles import (
    getSampleStyleSheet,
    ParagraphStyle
)

from reportlab.lib.enums import TA_CENTER

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable
)

# =========================================
# FLASK APPLICATION INITIALIZATION
# =========================================

app = Flask(__name__)

app.config.from_object(Config)

# CSRF Protection
csrf = CSRFProtect(app)


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    app.logger.warning("CSRF validation failed: %s", error.description)
    return (
        "Your form session has expired or the security token is invalid. "
        "Please go back, refresh the page, and try again.",
        400
    )


# =========================================
# AUTHENTICATION & ROLE-BASED AUTHORIZATION
# =========================================

@app.route("/login", methods=["GET", "POST"])
def login():

    # Already authenticated users should not see the login page.
    if session.get("user_id"):
        return redirect(url_for("home"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Please enter both username and password.", "error")
            return render_template("login.html")

        try:
            with get_db_connection() as connection:
                with connection.cursor() as cursor:
                    cursor.execute("""
                        SELECT
                            user_id,
                            full_name,
                            username,
                            password_hash,
                            role
                        FROM users
                        WHERE username = %s
                          AND is_active = TRUE;
                    """, (username,))

                    user = cursor.fetchone()

            if not user or not check_password_hash(user[3], password):
                flash("Invalid username or password.", "error")
                return render_template("login.html")

            # Regenerate the session after successful authentication.
            session.clear()
            session.permanent = True
            session["user_id"] = user[0]
            session["show_intro"] = True  # play the post-login transition once

            flash(f"Welcome back, {user[1]}.", "success")

            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)

            return redirect(url_for("home"))

        except Exception:
            app.logger.exception("MEDLAB login failed.")
            flash("Unable to sign in right now. Please try again.", "error")
            return render_template("login.html"), 500

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been signed out successfully.", "success")
    return redirect(url_for("login"))


@app.before_request
def authenticate_and_authorize_request():

    # Login and static assets are the only public endpoints.
    if request.endpoint in {"login", "static"}:
        return None

    user_id = session.get("user_id")

    if not user_id:
        return redirect(
            url_for("login", next=request.full_path)
        )

    try:
        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT user_id, full_name, username, role
                    FROM users
                    WHERE user_id = %s
                      AND is_active = TRUE;
                """, (user_id,))

                user = cursor.fetchone()

    except Exception:
        app.logger.exception("MEDLAB authentication lookup failed.")
        session.clear()
        return "Authentication service temporarily unavailable.", 503

    if not user:
        session.clear()
        flash("Your account is inactive or no longer available.", "error")
        return redirect(url_for("login"))

    g.current_user = {
        "user_id": user[0],
        "full_name": user[1],
        "username": user[2],
        "role": user[3]
    }

    all_roles = {"admin", "receptionist", "technician"}

    # Viewer is read-only: it may open these pages but never change data.
    view_roles = all_roles | {"viewer"}

    # Server-side permissions. Hiding a button in HTML is not security;
    # every restricted request is checked here as well.
    permissions = {
        "logout": {
            "POST": view_roles
        },
        "home": {
            "GET": view_roles
        },
        "patients": {
            "GET": view_roles,
            "POST": {"admin", "receptionist"}
        },
        "edit_patient": {
            "GET": all_roles,
            "POST": {"admin", "receptionist"}
        },
        "delete_patient": {
            "POST": {"admin"}
        },
        "user_management": {
            "GET": {"admin"},
            "POST": {"admin"}
        },
        "database_check": {
            "GET": {"admin"}
        },
        "test_management": {
            "GET": view_roles,
            "POST": {"admin"}
        },
        "edit_test": {
            "GET": all_roles,
            "POST": {"admin"}
        },
        "toggle_test": {
            "POST": {"admin"}
        },
        "sample_management": {
            "GET": view_roles,
            "POST": {"admin", "receptionist"}
        },
        "sample_status": {
            "GET": view_roles,
            "POST": {"admin", "receptionist"}
        },
        "test_assignments": {
            "GET": view_roles,
            "POST": {"admin", "receptionist"}
        },
        "test_processing": {
            "GET": view_roles,
            "POST": {"admin", "technician"}
        },
        "test_results": {
            "GET": view_roles,
            "POST": {"admin", "technician"}
        },
        "sample_tracking": {
            "GET": view_roles
        },
        "result_verification": {
            "GET": {"admin"},
            "POST": {"admin"}
        },
        "reports": {
            "GET": view_roles
        },
        "download_report": {
            "GET": view_roles
        }
    }

    endpoint_permissions = permissions.get(request.endpoint)

    # Fail closed: any new route must be explicitly added to this map.
    if endpoint_permissions is None:
        abort(403)

    allowed_roles = endpoint_permissions.get(request.method, set())

    if g.current_user["role"] not in allowed_roles:
        abort(403)

    return None


@app.context_processor
def inject_authenticated_user():
    return {
        "current_user": getattr(g, "current_user", None),
        "now_year": datetime.now().year
    }



# =========================================
# DASHBOARD
# =========================================

def dashboard_extras():
    """Monthly series, specimen mix and average turnaround for the dashboard."""
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT to_char(m, 'Mon'),
                  (SELECT COUNT(*) FROM samples WHERE date_trunc('month', collection_date) = m),
                  (SELECT COUNT(DISTINCT patient_id) FROM samples WHERE date_trunc('month', collection_date) = m),
                  (SELECT COUNT(*) FROM test_results WHERE date_trunc('month', verified_at) = m)
                FROM generate_series(date_trunc('month', LOCALTIMESTAMP) - INTERVAL '11 months',
                                     date_trunc('month', LOCALTIMESTAMP), INTERVAL '1 month') AS m
                ORDER BY m
            """)
            months = cursor.fetchall()
            cursor.execute("SELECT specimen_type, COUNT(*) FROM samples GROUP BY 1 ORDER BY 2 DESC LIMIT 5")
            specimens = cursor.fetchall()
            cursor.execute("""
                SELECT ROUND(AVG(EXTRACT(EPOCH FROM (tr.verified_at - s.collection_date)) / 3600))
                FROM test_results tr
                JOIN sample_tests st ON st.sample_test_id = tr.sample_test_id
                JOIN samples s ON s.sample_id = st.sample_id
                WHERE tr.verified_at IS NOT NULL
            """)
            hours = cursor.fetchone()[0]
    return {"months": [list(r) for r in months], "specimens": [list(r) for r in specimens],
            "hours": int(hours) if hours is not None else None}


app.add_template_global(dashboard_extras)


@app.route("/")
def home():

    try:
        with get_db_connection() as connection:
            with connection.cursor() as cursor:

                # Dashboard Statistics
                cursor.execute("""
                    SELECT
                        (SELECT COUNT(*) FROM patients),
                        (SELECT COUNT(*) FROM samples),
                        (SELECT COUNT(*) FROM tests
                         WHERE is_active = TRUE),
                        (
                            SELECT COUNT(*)
                            FROM sample_tests st
                            LEFT JOIN test_results tr
                            ON st.sample_test_id = tr.sample_test_id
                            WHERE st.test_status != 'Cancelled'
                            AND tr.result_id IS NULL
                        );
                """)

                statistics = cursor.fetchone()

                # Recent Samples
                cursor.execute("""
                    SELECT
                        s.sample_code,
                        p.full_name,
                        s.specimen_type,
                        s.current_status,
                        s.collection_date
                    FROM samples s
                    JOIN patients p
                    ON s.patient_id = p.patient_id
                    ORDER BY s.collection_date DESC
                    LIMIT 5;
                """)

                recent_samples = cursor.fetchall()

                # Sample Status Overview
                cursor.execute("""
                    SELECT
                        current_status,
                        COUNT(*)
                    FROM samples
                    GROUP BY current_status
                    ORDER BY current_status;
                """)

                status_overview = cursor.fetchall()

                total_samples = statistics[1] or 0

                status_overview = [
                    (
                        status[0],
                        status[1],
                        (status[1] / total_samples * 100)
                        if total_samples > 0 else 0
                    )
                    for status in status_overview
                ]

                # Monthly Sample Statistics
                cursor.execute("""
                    SELECT
                        TO_CHAR(months.month_start, 'Mon YYYY'),
                        COUNT(samples.sample_id)
                    FROM GENERATE_SERIES(
                        DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '5 months',
                        DATE_TRUNC('month', CURRENT_DATE),
                        INTERVAL '1 month'
                    ) AS months(month_start)
                    LEFT JOIN samples
                        ON DATE_TRUNC('month', samples.collection_date)
                        = months.month_start
                    GROUP BY months.month_start
                    ORDER BY months.month_start;
                """)

                monthly_samples = cursor.fetchall()

                # Most Requested Laboratory Tests
                cursor.execute("""
                    SELECT
                        t.test_name,
                        COUNT(st.sample_test_id)
                    FROM tests t
                    LEFT JOIN sample_tests st
                    ON t.test_id = st.test_id
                    GROUP BY t.test_id, t.test_name
                    ORDER BY COUNT(st.sample_test_id) DESC
                    LIMIT 5;
                """)

                test_statistics = cursor.fetchall()

        return render_template(
            "dashboard.html",
            statistics=statistics,
            recent_samples=recent_samples,
            status_overview=status_overview,
            monthly_samples=monthly_samples,
            test_statistics=test_statistics
        )

    except Exception as error:
        return f"Dashboard Error: {error}", 500


# =========================================
# PATIENT MANAGEMENT - VALIDATION & SECURITY
# =========================================

def validate_patient_form():

    import re

    full_name = request.form.get("full_name", "").strip()
    date_of_birth = request.form.get("date_of_birth", "").strip()
    gender = request.form.get("gender", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()

    # -----------------------------------------
    # FULL NAME VALIDATION
    # -----------------------------------------

    if not full_name:
        return None, "Patient name is required."

    if len(full_name) > 120:
        return None, "Patient name cannot exceed 120 characters."

    if not any(character.isalpha() for character in full_name):
        return None, "Please enter a valid patient name."

    if any(ord(character) < 32 for character in full_name):
        return None, "Patient name contains invalid characters."

    # -----------------------------------------
    # DATE OF BIRTH VALIDATION
    # -----------------------------------------

    dob_value = None

    if date_of_birth:

        try:
            dob_value = datetime.strptime(
                date_of_birth,
                "%Y-%m-%d"
            ).date()

        except ValueError:
            return None, "Please enter a valid date of birth."

        if dob_value > datetime.now().date():
            return None, "Date of birth cannot be in the future."

    # -----------------------------------------
    # GENDER VALIDATION
    # -----------------------------------------

    allowed_genders = {
        "Male",
        "Female",
        "Other",
        "Prefer not to say"
    }

    if gender and gender not in allowed_genders:
        return None, "Please select a valid gender."

    # -----------------------------------------
    # PHONE VALIDATION
    # -----------------------------------------

    if phone:

        if len(phone) > 20:
            return None, "Phone number cannot exceed 20 characters."

        if not any(character.isdigit() for character in phone):
            return None, "Please enter a valid phone number."

        if not all(
            character.isdigit() or character in "+-(). "
            for character in phone
        ):
            return None, "Phone number contains invalid characters."

    # -----------------------------------------
    # EMAIL VALIDATION
    # -----------------------------------------

    if email:

        if len(email) > 120:
            return None, "Email cannot exceed 120 characters."

        email_pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

        if not re.fullmatch(email_pattern, email):
            return None, "Please enter a valid email address."

    # -----------------------------------------
    # ADDRESS VALIDATION
    # -----------------------------------------

    if len(address) > 2000:
        return None, "Address cannot exceed 2000 characters."

    # -----------------------------------------
    # VALIDATED DATA
    # -----------------------------------------

    patient_data = {
        "full_name": full_name,
        "date_of_birth": dob_value,
        "gender": gender or None,
        "phone": phone or None,
        "email": email or None,
        "address": address or None
    }

    return patient_data, None


# =========================================
# PATIENT REGISTRATION
# =========================================

@app.route("/patients", methods=["GET", "POST"])
def patients():

    if request.method == "POST":

        patient_data, validation_error = validate_patient_form()

        if validation_error:
            flash(validation_error, "error")
            return redirect(url_for("patients"))

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    cursor.execute("""
                        INSERT INTO patients
                        (
                            full_name,
                            date_of_birth,
                            gender,
                            phone,
                            email,
                            address
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (
                        patient_data["full_name"],
                        patient_data["date_of_birth"],
                        patient_data["gender"],
                        patient_data["phone"],
                        patient_data["email"],
                        patient_data["address"]
                    ))

            flash(
                "Patient registered successfully!",
                "success"
            )

        except Exception:

            app.logger.exception(
                "Patient registration failed."
            )

            flash(
                "Unable to register patient. Please try again.",
                "error"
            )

        return redirect(url_for("patients"))

    # -----------------------------------------
    # FETCH PATIENT RECORDS
    # -----------------------------------------

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        patient_id,
                        full_name,
                        date_of_birth,
                        gender,
                        phone,
                        email
                    FROM patients
                    ORDER BY patient_id DESC;
                """)

                patient_list = cursor.fetchall()

        return render_template(
            "patients.html",
            patients=patient_list
        )

    except Exception:

        app.logger.exception(
            "Patient records could not be retrieved."
        )

        return "Unable to load patient records. Please try again.", 500


# =========================================
# EDIT PATIENT
# =========================================

@app.route("/patients/edit/<int:patient_id>", methods=["GET", "POST"])
def edit_patient(patient_id):

    if request.method == "POST":

        patient_data, validation_error = validate_patient_form()

        if validation_error:

            flash(validation_error, "error")

            return redirect(
                url_for(
                    "edit_patient",
                    patient_id=patient_id
                )
            )

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    cursor.execute("""
                        UPDATE patients

                        SET
                            full_name = %s,
                            date_of_birth = %s,
                            gender = %s,
                            phone = %s,
                            email = %s,
                            address = %s

                        WHERE patient_id = %s
                    """, (
                        patient_data["full_name"],
                        patient_data["date_of_birth"],
                        patient_data["gender"],
                        patient_data["phone"],
                        patient_data["email"],
                        patient_data["address"],
                        patient_id
                    ))

                    if cursor.rowcount == 0:

                        flash(
                            "Patient not found.",
                            "error"
                        )

                        return redirect(
                            url_for("patients")
                        )

            flash(
                "Patient updated successfully!",
                "success"
            )

        except Exception:

            app.logger.exception(
                "Patient update failed. Patient ID: %s",
                patient_id
            )

            flash(
                "Unable to update patient. Please try again.",
                "error"
            )

        return redirect(url_for("patients"))

    # -----------------------------------------
    # FETCH PATIENT FOR EDITING
    # -----------------------------------------

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        patient_id,
                        full_name,
                        date_of_birth,
                        gender,
                        phone,
                        email,
                        address

                    FROM patients

                    WHERE patient_id = %s
                """, (patient_id,))

                patient = cursor.fetchone()

        if not patient:

            flash(
                "Patient not found.",
                "error"
            )

            return redirect(url_for("patients"))

        return render_template(
            "edit_patient.html",
            patient=patient
        )

    except Exception:

        app.logger.exception(
            "Unable to load patient for editing. Patient ID: %s",
            patient_id
        )

        return "Unable to load patient information. Please try again.", 500


# =========================================
# DELETE PATIENT
# =========================================

@app.route("/patients/delete/<int:patient_id>", methods=["POST"])
def delete_patient(patient_id):

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                # ---------------------------------
                # CHECK LINKED LABORATORY SAMPLES
                # ---------------------------------

                cursor.execute("""
                    SELECT EXISTS (
                        SELECT 1

                        FROM samples

                        WHERE patient_id = %s
                    )
                """, (patient_id,))

                has_samples = cursor.fetchone()[0]

                if has_samples:

                    flash(
                        "This patient cannot be deleted because laboratory samples are linked to this record.",
                        "error"
                    )

                    return redirect(
                        url_for("patients")
                    )

                # ---------------------------------
                # DELETE PATIENT
                # ---------------------------------

                cursor.execute("""
                    DELETE FROM patients

                    WHERE patient_id = %s
                """, (patient_id,))

                if cursor.rowcount == 0:

                    flash(
                        "Patient not found.",
                        "error"
                    )

                else:

                    flash(
                        "Patient deleted successfully!",
                        "success"
                    )

        return redirect(url_for("patients"))

    except Exception:

        app.logger.exception(
            "Patient deletion failed. Patient ID: %s",
            patient_id
        )

        flash(
            "Unable to delete patient. The record may have linked laboratory data.",
            "error"
        )

        return redirect(url_for("patients"))


# Database Connection Test
# =========================================
# STAFF USER MANAGEMENT (ADMIN ONLY)
# =========================================

STAFF_ROLES = ("admin", "receptionist", "technician", "viewer")


@app.route("/users", methods=["GET", "POST"])
def user_management():

    form = {}

    if request.method == "POST":

        form = {
            "full_name": request.form.get("full_name", "").strip(),
            "username": request.form.get("username", "").strip(),
            "role": request.form.get("role", "")
        }
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        error = None

        if not all(form.values()) or not password:
            error = "All fields are required."
        elif len(form["full_name"]) > 120 or len(form["username"]) > 80:
            error = "Full name or username is too long."
        elif " " in form["username"]:
            error = "Username cannot contain spaces."
        elif form["role"] not in STAFF_ROLES:
            error = "Please select a valid role."
        elif len(password) < 8:
            error = "Password must be at least 8 characters."
        elif password != confirm_password:
            error = "Passwords do not match."

        if not error:
            try:
                with get_db_connection() as connection:
                    with connection.cursor() as cursor:
                        cursor.execute("""
                            INSERT INTO users
                                (full_name, username, password_hash, role)
                            SELECT %s, %s, %s, %s
                            WHERE NOT EXISTS (
                                SELECT 1 FROM users
                                WHERE LOWER(username) = LOWER(%s)
                            )
                            ON CONFLICT (username) DO NOTHING
                            RETURNING user_id;
                        """, (
                            form["full_name"],
                            form["username"],
                            generate_password_hash(password),
                            form["role"],
                            form["username"]
                        ))

                        created = cursor.fetchone()

                if created:
                    flash("User account created successfully.", "success")
                    return redirect(url_for("user_management"))

                error = "This username already exists."

            except Exception:
                app.logger.exception("Unable to create user account.")
                error = "Unable to create the user. Please try again."

        flash(error, "error")

    users = []

    try:
        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT full_name, username, role, is_active
                    FROM users
                    ORDER BY user_id;
                """)
                users = cursor.fetchall()

    except Exception:
        app.logger.exception("Unable to load user accounts.")
        flash("Unable to load user accounts.", "error")

    return render_template(
        "users.html",
        users=users,
        form=form,
        roles=STAFF_ROLES
    )


@app.route("/db-check")
def database_check():

    try:
        with get_db_connection() as connection:
            return "PostgreSQL Database Connected Successfully!"

    except Exception as error:
        return f"Database Error: {error}", 500

# =========================================
# TEST MANAGEMENT
# =========================================

from decimal import Decimal, InvalidOperation


def validate_test_form():

    test_code = request.form.get(
        "test_code", ""
    ).strip().upper()

    test_name = request.form.get(
        "test_name", ""
    ).strip()

    description = request.form.get(
        "description", ""
    ).strip()

    price_input = request.form.get(
        "price", ""
    ).strip()

    # =====================================
    # TEST CODE VALIDATION
    # =====================================

    if not test_code:
        return None, "Test code is required."

    if len(test_code) > 20:
        return None, "Test code cannot exceed 20 characters."

    if not any(char.isalnum() for char in test_code):
        return None, "Test code must contain letters or numbers."

    if any(ord(char) < 32 for char in test_code):
        return None, "Test code contains invalid characters."

    # =====================================
    # TEST NAME VALIDATION
    # =====================================

    if not test_name:
        return None, "Test name is required."

    if len(test_name) > 120:
        return None, "Test name cannot exceed 120 characters."

    if not any(char.isalpha() for char in test_name):
        return None, "Test name must contain alphabetic characters."

    if any(ord(char) < 32 for char in test_name):
        return None, "Test name contains invalid characters."

    # =====================================
    # DESCRIPTION VALIDATION
    # =====================================

    if len(description) > 2000:
        return None, "Description cannot exceed 2000 characters."

    if any(ord(char) < 32 and char not in "\n\r\t" for char in description):
        return None, "Description contains invalid characters."

    # =====================================
    # PRICE VALIDATION
    # NUMERIC(10,2)
    # =====================================

    if not price_input:
        return None, "Test price is required."

    try:

        price = Decimal(price_input)

        if not price.is_finite():
            return None, "Please enter a valid test price."

        if price < 0:
            return None, "Test price cannot be negative."

        if price > Decimal("99999999.99"):
            return None, "Test price exceeds the maximum allowed amount."

        decimal_places = max(
            0,
            -price.as_tuple().exponent
        )

        if decimal_places > 2:
            return None, "Test price cannot have more than 2 decimal places."

        price = price.quantize(Decimal("0.01"))

    except (InvalidOperation, ValueError):
        return None, "Please enter a valid test price."

    # =====================================
    # VALIDATED DATA
    # =====================================

    return {
        "test_code": test_code,
        "test_name": test_name,
        "description": description or None,
        "price": price
    }, None


def handle_test_database_error(error, action):

    app.logger.exception(
        "Test Management %s failed.",
        action
    )

    if getattr(error, "sqlstate", None) == "23505":

        flash(
            "A test with this code or name already exists.",
            "error"
        )

    else:

        flash(
            f"Unable to {action.lower()} laboratory test. Please try again.",
            "error"
        )


# =========================================
# ADD / VIEW LABORATORY TESTS
# =========================================

@app.route("/tests", methods=["GET", "POST"])
def test_management():

    # =====================================
    # ADD NEW TEST
    # =====================================

    if request.method == "POST":

        test_data, error = validate_test_form()

        if error:

            flash(error, "error")

            return redirect(
                url_for("test_management")
            )

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    cursor.execute("""
                        INSERT INTO tests (
                            test_code,
                            test_name,
                            description,
                            price
                        )
                        VALUES (%s, %s, %s, %s)
                    """, (
                        test_data["test_code"],
                        test_data["test_name"],
                        test_data["description"],
                        test_data["price"]
                    ))

            flash(
                "New laboratory test added successfully!",
                "success"
            )

        except Exception as error:

            handle_test_database_error(
                error,
                "Add"
            )

        return redirect(
            url_for("test_management")
        )

    # =====================================
    # FETCH TEST LIST
    # =====================================

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        test_id,
                        test_code,
                        test_name,
                        description,
                        price,
                        is_active
                    FROM tests
                    ORDER BY test_id DESC
                """)

                test_list = cursor.fetchall()

        return render_template(
            "test_management.html",
            tests=test_list
        )

    except Exception:

        app.logger.exception(
            "Unable to load laboratory tests."
        )

        flash(
            "Unable to load laboratory tests. Please try again.",
            "error"
        )

        return redirect(
            url_for("home")
        )


# =========================================
# EDIT LABORATORY TEST
# =========================================

@app.route(
    "/tests/edit/<int:test_id>",
    methods=["GET", "POST"]
)
def edit_test(test_id):

    # =====================================
    # UPDATE TEST
    # =====================================

    if request.method == "POST":

        test_data, error = validate_test_form()

        if error:

            flash(error, "error")

            return redirect(
                url_for(
                    "edit_test",
                    test_id=test_id
                )
            )

        try:

            with get_db_connection() as connection:

                with connection.cursor() as cursor:

                    cursor.execute("""
                        UPDATE tests
                        SET
                            test_code = %s,
                            test_name = %s,
                            description = %s,
                            price = %s
                        WHERE test_id = %s
                    """, (
                        test_data["test_code"],
                        test_data["test_name"],
                        test_data["description"],
                        test_data["price"],
                        test_id
                    ))

                    if cursor.rowcount == 0:

                        flash(
                            "Laboratory test not found.",
                            "error"
                        )

                        return redirect(
                            url_for("test_management")
                        )

            flash(
                "Laboratory test updated successfully!",
                "success"
            )

        except Exception as error:

            handle_test_database_error(
                error,
                "Update"
            )

        return redirect(
            url_for("test_management")
        )

    # =====================================
    # FETCH TEST FOR EDITING
    # =====================================

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        test_id,
                        test_code,
                        test_name,
                        description,
                        price,
                        is_active
                    FROM tests
                    WHERE test_id = %s
                """, (test_id,))

                test = cursor.fetchone()

        if not test:

            flash(
                "Laboratory test not found.",
                "error"
            )

            return redirect(
                url_for("test_management")
            )

        return render_template(
            "edit_test.html",
            test=test
        )

    except Exception:

        app.logger.exception(
            "Unable to load test for editing."
        )

        flash(
            "Unable to load laboratory test. Please try again.",
            "error"
        )

        return redirect(
            url_for("test_management")
        )


# =========================================
# ACTIVATE / DEACTIVATE LABORATORY TEST
# =========================================

@app.route(
    "/tests/toggle/<int:test_id>",
    methods=["POST"]
)
def toggle_test(test_id):

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    UPDATE tests
                    SET is_active = NOT is_active
                    WHERE test_id = %s
                """, (test_id,))

                if cursor.rowcount == 0:

                    flash(
                        "Laboratory test not found.",
                        "error"
                    )

                else:

                    flash(
                        "Test activation status updated successfully!",
                        "success"
                    )

    except Exception:

        app.logger.exception(
            "Unable to change laboratory test status."
        )

        flash(
            "Unable to update test status. Please try again.",
            "error"
        )

    return redirect(
        url_for("test_management")
    )


# =========================================
# END TEST MANAGEMENT
# =========================================

# =========================================
# SAMPLE REGISTRATION
# =========================================

def validate_sample_form():

    patient_input = request.form.get("patient_id", "").strip()
    specimen_type = request.form.get("specimen_type", "").strip()
    notes = request.form.get("notes", "").strip()
    selected_tests = request.form.getlist("test_ids")

    if not patient_input.isdigit():
        return None, "Please select a valid patient."

    patient_id = int(patient_input)

    if patient_id <= 0:
        return None, "Invalid patient selection."

    if not specimen_type:
        return None, "Specimen type is required."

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

        if not selected_id.strip().isdigit():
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

        sample_code = (
            f"LAB-{datetime.now().strftime('%Y%m%d')}-"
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

            flash(str(error), "error")

        except Exception as error:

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

        return redirect(url_for("sample_management"))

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


# =========================================
# END SAMPLE REGISTRATION
# =========================================


# =========================================
# SAMPLE STATUS
# =========================================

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
                            DO NOTHING;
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

                    # =================================
                    # CALCULATE SAMPLE TEST PROGRESS
                    # =================================

                    cursor.execute("""
                        SELECT
                            COUNT(*) FILTER (
                                WHERE test_status != 'Cancelled'
                            ),

                            COUNT(*) FILTER (
                                WHERE test_status = 'Completed'
                            ),

                            COUNT(*) FILTER (
                                WHERE test_status = 'In Progress'
                            )

                        FROM sample_tests
                        WHERE sample_id = %s;
                    """, (sample_id,))

                    progress = cursor.fetchone()

                    active_tests = progress[0] or 0
                    completed_tests = progress[1] or 0
                    running_tests = progress[2] or 0

                    # =================================
                    # DETERMINE OVERALL SAMPLE STATUS
                    # =================================

                    new_sample_status = None

                    if (
                        active_tests > 0
                        and completed_tests == active_tests
                    ):

                        new_sample_status = "Testing Completed"

                    elif running_tests > 0:

                        new_sample_status = "Under Testing"

                    # =================================
                    # SYNCHRONIZE SAMPLE STATUS
                    # =================================

                    if (
                        new_sample_status
                        and old_sample_status in [
                            "Received at Laboratory",
                            "Under Testing"
                        ]
                        and old_sample_status != new_sample_status
                    ):

                        cursor.execute("""
                            UPDATE samples
                            SET current_status = %s
                            WHERE sample_id = %s;
                        """, (
                            new_sample_status,
                            sample_id
                        ))

                        # Record authenticated user in history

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
                            old_sample_status,
                            new_sample_status,
                            g.current_user["user_id"],
                            "Automatically updated through Test Processing."
                        ))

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

        # =====================================
        # VALIDATE RESULT VALUE
        # =====================================

        if not result_value:

            flash(
                "Please enter a laboratory test result.",
                "error"
            )

            return redirect(url_for("test_results"))

        if len(result_value) > 500:

            flash(
                "Result value cannot exceed 500 characters.",
                "error"
            )

            return redirect(url_for("test_results"))

        # =====================================
        # VALIDATE FIELD LENGTHS
        # =====================================

        if len(unit) > 50:

            flash(
                "Unit cannot exceed 50 characters.",
                "error"
            )

            return redirect(url_for("test_results"))

        if len(reference_range) > 100:

            flash(
                "Reference range cannot exceed 100 characters.",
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

                    app.logger.info(
                        "RESULT ENTRY DIAGNOSTIC: "
                        "assignment_id=%s, current_user=%s, user_id=%s",
                        sample_test_id,
                        g.current_user,
                        current_user_id
                    )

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

                    app.logger.info(
                        "RESULT ENTRY INSERT RETURNING: "
                        "result_id=%s, entered_by=%s",
                        inserted_result[0],
                        inserted_result[1]
                    )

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
                        t.test_name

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
            completed_tests=completed_tests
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

                    sample_test_id = result_data[0]
                    verified_at = result_data[1]
                    sample_id = result_data[2]
                    test_status = result_data[3]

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

                    # =================================
                    # CHECK ALL NON-CANCELLED ASSIGNMENTS
                    # =================================

                    cursor.execute("""
                        SELECT
                            COUNT(*) AS total_tests,

                            COUNT(*) FILTER (
                                WHERE tr.verified_at IS NOT NULL
                            ) AS verified_tests,

                            COUNT(*) FILTER (
                                WHERE tr.result_id IS NULL
                            ) AS missing_results

                        FROM sample_tests st

                        LEFT JOIN test_results tr
                            ON st.sample_test_id = tr.sample_test_id

                        WHERE st.sample_id = %s
                        AND st.test_status != 'Cancelled';
                    """, (sample_id,))

                    progress = cursor.fetchone()

                    total_tests = progress[0] or 0
                    verified_tests = progress[1] or 0
                    missing_results = progress[2] or 0

                    # =================================
                    # UPDATE SAMPLE WHEN ALL RESULTS VERIFIED
                    # =================================

                    all_results_verified = (
                        total_tests > 0
                        and total_tests == verified_tests
                        and missing_results == 0
                    )

                    if all_results_verified:

                        if old_status not in [
                            "Testing Completed",
                            "Report Ready"
                        ]:

                            flash(
                                "Result verified, but the sample "
                                "is not in an eligible reporting status.",
                                "warning"
                            )

                        elif old_status != "Report Ready":

                            cursor.execute("""
                                UPDATE samples

                                SET current_status = 'Report Ready'

                                WHERE sample_id = %s
                                AND current_status = %s;
                            """, (
                                sample_id,
                                old_status
                            ))

                            if cursor.rowcount == 1:

                                # Record authenticated verifier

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
                                    "Report Ready",
                                    verifier_id,
                                    "Automatically updated after all "
                                    "laboratory test results were verified."
                                ))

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
                        tr.entered_at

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

                pending_results = cursor.fetchall()

                # Retained for compatibility with existing template.
                # Verification identity is never taken from this list.

                cursor.execute("""
                    SELECT
                        user_id,
                        full_name,
                        role

                    FROM users

                    WHERE is_active = TRUE

                    ORDER BY full_name;
                """)

                verifiers = cursor.fetchall()

        return render_template(
            "result_verification.html",
            pending_results=pending_results,
            verifiers=verifiers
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
# LABORATORY REPORTS DASHBOARD
# =========================================

@app.route("/reports")
def reports():

    try:

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                # =====================================
                # REPORT DASHBOARD STATISTICS
                # =====================================

                cursor.execute("""
                    SELECT

                        (
                            SELECT COUNT(*)
                            FROM samples
                        ) AS total_samples,

                        (
                            SELECT COUNT(*)
                            FROM patients
                        ) AS total_patients,

                        (
                            SELECT COUNT(*)
                            FROM sample_tests
                            WHERE test_status != 'Cancelled'
                        ) AS total_tests,

                        (
                            SELECT COUNT(*)
                            FROM test_results
                            WHERE verified_at IS NOT NULL
                        ) AS verified_results,

                        (
                            SELECT COUNT(*)

                            FROM sample_tests st

                            LEFT JOIN test_results tr
                                ON st.sample_test_id = tr.sample_test_id

                            WHERE st.test_status = 'Completed'

                            AND (
                                tr.result_id IS NULL
                                OR tr.verified_at IS NULL
                            )
                        ) AS pending_results;

                """)

                statistics = cursor.fetchone()

                (
                    total_samples,
                    total_patients,
                    total_tests,
                    verified_results,
                    pending_results
                ) = statistics

                # =====================================
                # VERIFIED LABORATORY REPORTS
                # =====================================

                cursor.execute("""
                    SELECT

                        tr.result_id,
                        s.sample_code,
                        p.full_name,
                        t.test_name,
                        tr.result_value,
                        tr.unit,
                        tr.verified_at

                    FROM test_results tr

                    INNER JOIN sample_tests st
                        ON tr.sample_test_id = st.sample_test_id

                    INNER JOIN samples s
                        ON st.sample_id = s.sample_id

                    INNER JOIN patients p
                        ON s.patient_id = p.patient_id

                    INNER JOIN tests t
                        ON st.test_id = t.test_id

                    WHERE tr.verified_at IS NOT NULL

                    ORDER BY
                        tr.verified_at DESC,
                        tr.result_id DESC;

                """)

                verified_reports = cursor.fetchall()

        # =====================================
        # RENDER REPORTS DASHBOARD
        # =====================================

        return render_template(
            "reports.html",

            total_samples=total_samples,
            total_patients=total_patients,
            total_tests=total_tests,

            verified_results=verified_results,
            pending_results=pending_results,

            verified_reports=verified_reports
        )

    except Exception:

        app.logger.exception(
            "Unable to load laboratory reports dashboard."
        )

        flash(
            "Unable to load laboratory reports. Please try again.",
            "error"
        )

        return redirect(url_for("home"))


# =========================================
# DOWNLOAD VERIFIED LABORATORY REPORT
# PROFESSIONAL PDF GENERATION
# =========================================

# =========================================
# DOWNLOAD VERIFIED LABORATORY REPORT
# PROFESSIONAL PDF GENERATION
# =========================================

def result_flag(value, reference):
    """Return HIGH/LOW only when value and range are clearly numeric."""
    number = r"(\d+(?:\.\d+)?)"
    try:
        measured = float(str(value).strip())
    except ValueError:
        return ""
    text = str(reference or "").strip().replace("\u2013", "-")
    between = re.fullmatch(number + r"\s*-\s*" + number, text)
    if between:
        low, high = float(between[1]), float(between[2])
        return "LOW" if measured < low else "HIGH" if measured > high else ""
    limit = re.fullmatch(r"([<>])\s*" + number, text)
    if limit:
        if limit[1] == "<" and measured >= float(limit[2]):
            return "HIGH"
        if limit[1] == ">" and measured <= float(limit[2]):
            return "LOW"
    return ""


@app.route("/reports/download/<int:result_id>")
def download_report(result_id):

    # =====================================
    # VALIDATE REPORT ID
    # =====================================

    if result_id <= 0:
        abort(404)

    try:

        # =====================================
        # FETCH VERIFIED REPORT
        # =====================================

        with get_db_connection() as connection:

            with connection.cursor() as cursor:

                cursor.execute("""
                    SELECT
                        tr.result_id,
                        tr.result_value,
                        tr.unit,
                        tr.reference_range,
                        tr.remarks,
                        tr.entered_at,
                        tr.verified_at,

                        s.sample_code,
                        s.specimen_type,

                        p.full_name,
                        p.date_of_birth,
                        p.gender,
                        p.phone,

                        t.test_name,

                        u.full_name

                    FROM test_results tr

                    INNER JOIN sample_tests st
                        ON tr.sample_test_id = st.sample_test_id

                    INNER JOIN samples s
                        ON st.sample_id = s.sample_id

                    INNER JOIN patients p
                        ON s.patient_id = p.patient_id

                    INNER JOIN tests t
                        ON st.test_id = t.test_id

                    LEFT JOIN users u
                        ON tr.verified_by = u.user_id

                    WHERE tr.result_id = %s
                      AND tr.verified_at IS NOT NULL
                      AND st.test_status = 'Completed'

                    LIMIT 1;

                """, (result_id,))

                report = cursor.fetchone()

                history = []

                if report:
                    cursor.execute("""
                        SELECT
                            s.sample_code, s.specimen_type, s.collection_date,
                            t.test_name, tr.result_value, tr.unit,
                            tr.reference_range, tr.remarks,
                            tr.verified_at, u.full_name, s.patient_id
                        FROM test_results tr
                        INNER JOIN sample_tests st
                            ON tr.sample_test_id = st.sample_test_id
                        INNER JOIN samples s
                            ON st.sample_id = s.sample_id
                        INNER JOIN tests t
                            ON st.test_id = t.test_id
                        LEFT JOIN users u
                            ON tr.verified_by = u.user_id
                        WHERE s.patient_id = (
                                SELECT s2.patient_id
                                FROM test_results tr2
                                INNER JOIN sample_tests st2
                                    ON tr2.sample_test_id = st2.sample_test_id
                                INNER JOIN samples s2
                                    ON st2.sample_id = s2.sample_id
                                WHERE tr2.result_id = %s
                              )
                          AND tr.verified_at IS NOT NULL
                          AND st.test_status = 'Completed'
                        ORDER BY s.collection_date DESC, s.sample_id DESC, t.test_name;
                    """, (result_id,))

                    history = cursor.fetchall()

        # =====================================
        # REPORT NOT FOUND
        # =====================================

        if not report:
            abort(404)

        # =====================================
        # PDF DOCUMENT
        # =====================================

        (result_id_, value, unit, reference, remarks, entered_at, verified_at,
         sample_code, specimen, patient_name, dob, gender, phone,
         test_name, verified_by) = report

        pdf_buffer = BytesIO()
        page_width, page_height = A4
        margin = 42
        width = page_width - 2 * margin

        document = SimpleDocTemplate(
            pdf_buffer, pagesize=A4,
            leftMargin=margin, rightMargin=margin,
            topMargin=122, bottomMargin=72,
            title=f"MEDLAB Patient Report - {patient_name}",
            author="MEDLAB Laboratory Management System",
            subject="Verified Laboratory Test Report"
        )

        navy = colors.HexColor("#0F2A44")
        teal = colors.HexColor("#0F766E")
        tint = colors.HexColor("#F1F6F8")
        ink = colors.HexColor("#1F2937")
        gray = colors.HexColor("#64748B")
        line = colors.HexColor("#D8E2E8")

        def style(name, size=9.5, color=ink, bold=False, align=0):
            return ParagraphStyle(
                name, fontName="Helvetica-Bold" if bold else "Helvetica",
                fontSize=size, leading=size * 1.4,
                textColor=color, alignment=align
            )

        label = style("label", 8, gray)
        body = style("body")
        strong = style("strong", bold=True)
        section = style("section", 10.5, teal, True)
        head = style("head", 8.5, colors.white, True)
        result_style = style("result", 13, navy, True)

        def p(text, st=body):
            text = "-" if text in (None, "") else str(text)
            return Paragraph(escape(text).replace("\n", "<br/>"), st)

        def stamp(moment):
            return moment.strftime("%d %b %Y, %I:%M %p") if moment else "-"

        birth = "-"
        if dob:
            on = (verified_at or datetime.now()).date()
            age = on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
            birth = f"{dob.strftime('%d %b %Y')} ({age} years)"

        patient_id = history[0][10]
        latest = max(row[8] for row in history)

        # Patient details, two columns
        details = Table(
            [
                [p("Patient Name", label), p(patient_name, strong),
                 p("Patient ID", label), p(patient_id, strong)],
                [p("Date of Birth", label), p(birth),
                 p("Total Tests", label), p(len(history))],
                [p("Gender", label), p(gender),
                 p("Last Verified", label), p(stamp(latest))],
                [p("Phone", label), p(phone),
                 p("Printed On", label), p(stamp(datetime.now()))],
            ],
            colWidths=[width * w for w in (0.15, 0.37, 0.14, 0.34)]
        )
        details.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), tint),
            ("BOX", (0, 0), (-1, -1), 0.6, line),
            ("LINEAFTER", (1, 0), (1, -1), 0.6, line),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))

        samples = {}
        for row in history:
            samples.setdefault(row[0], []).append(row)

        elements = [details, Spacer(1, 18)]
        flagged = 0

        for code, rows in samples.items():
            table_rows = [
                [p(f"Sample: {code}  |  {rows[0][1]}  |  Collected: {stamp(rows[0][2])}",
                   style("bar", 9, teal, True)), "", "", "", ""],
                [p("TEST", head), p("RESULT", head), p("UNIT", head),
                 p("REFERENCE RANGE", head), p("FLAG", head)],
            ]

            for row in rows:
                flag = result_flag(row[4], row[6])
                flagged += bool(flag)
                name = [p(row[3], strong)]
                if row[7]:
                    name.append(p(f"Remarks: {row[7]}", label))
                table_rows.append([
                    name,
                    p(row[4], style("value", 10.5, navy, True)),
                    p(row[5]),
                    p(row[6]),
                    Paragraph(flag, style("flag", 9, colors.HexColor("#B91C1C"), True)),
                ])

            verifiers = ", ".join(sorted({row[9] or "Unknown" for row in rows}))
            table_rows.append(
                [p(f"Verified by: {verifiers}", label), "", "", "", ""]
            )

            table = Table(
                table_rows,
                colWidths=[width * w for w in (0.34, 0.22, 0.12, 0.22, 0.10)],
                repeatRows=2, splitInRow=1
            )
            table.setStyle(TableStyle([
                ("SPAN", (0, 0), (-1, 0)),
                ("SPAN", (0, -1), (-1, -1)),
                ("BACKGROUND", (0, 0), (-1, 0), tint),
                ("BACKGROUND", (0, 1), (-1, 1), navy),
                ("LINEBELOW", (0, 2), (-1, -2), 0.6, line),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            elements += [table, Spacer(1, 16)]

        summary = f"{len(history)} verified test(s), {len(samples)} sample(s)."
        if flagged:
            summary += f" {flagged} result(s) marked outside the reference range."

        elements += [
            p(summary, strong),
            Spacer(1, 6),
            p("Flags are shown only where the result and reference range are numeric. "
              "Please discuss these results with your doctor.", label),
            Spacer(1, 14),
            p("*** End of Report ***", style("end", 8, gray, True, 1)),
        ]

        logo = os.path.join(app.static_folder, "images", "medlab_logo.png")

        def draw_page(canvas, doc):
            canvas.saveState()
            top = page_height - 40

            if os.path.exists(logo):
                canvas.drawImage(
                    logo, margin, top - 52, width=52, height=52,
                    preserveAspectRatio=True, mask="auto"
                )

            canvas.setFillColor(navy)
            canvas.setFont("Helvetica-Bold", 24)
            canvas.drawString(margin + 64, top - 26, "MEDLAB")
            canvas.setFillColor(gray)
            canvas.setFont("Helvetica", 9)
            canvas.drawString(margin + 64, top - 42, "Medical Laboratory")

            canvas.setFillColor(navy)
            canvas.setFont("Helvetica-Bold", 13)
            canvas.drawRightString(page_width - margin, top - 22, "PATIENT REPORT")
            canvas.setFillColor(teal)
            canvas.setFont("Helvetica-Bold", 9)
            canvas.drawRightString(page_width - margin, top - 40, "VERIFIED")

            canvas.setStrokeColor(teal)
            canvas.setLineWidth(2)
            canvas.line(margin, top - 64, page_width - margin, top - 64)

            canvas.setStrokeColor(line)
            canvas.setLineWidth(0.8)
            canvas.line(margin, 50, page_width - margin, 50)
            canvas.setFillColor(gray)
            canvas.setFont("Helvetica", 8)
            canvas.drawString(margin, 36, "MEDLAB | Accurate Results. Better Healthcare.")
            canvas.drawRightString(page_width - margin, 36, f"Page {doc.page}")
            canvas.restoreState()

        document.build(elements, onFirstPage=draw_page, onLaterPages=draw_page)

        pdf_buffer.seek(0)

        return send_file(

            pdf_buffer,

            as_attachment=True,

            download_name=(
                f"MEDLAB_Patient_Report_{history[0][10]}.pdf"
            ),

            mimetype="application/pdf"

        )

    # =====================================
    # PRESERVE HTTP ERRORS
    # =====================================

    except HTTPException:
        raise

    # =====================================
    # HANDLE UNEXPECTED ERRORS
    # =====================================

    except Exception:

        app.logger.exception(
            "PDF report generation failed for result ID %s.",
            result_id
        )

        flash(
            "Unable to generate the laboratory report.",
            "error"
        )

        return redirect(url_for("reports"))

if __name__ == "__main__":
    app.run(debug=False)