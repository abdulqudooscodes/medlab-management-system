from flask import (
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    g,
    abort,
)
from werkzeug.security import check_password_hash
from db import get_db_connection
from security import clear_failures, is_locked, record_failure
from notify import notify
from datetime import datetime
from core import app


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

        attempt = ("staff", request.remote_addr, username.lower())

        if is_locked(attempt):
            flash("Too many failed attempts. Please try again in 15 minutes.", "error")
            return render_template("login.html"), 429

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
                record_failure(attempt)
                flash("Invalid username or password.", "error")
                return render_template("login.html")

            # Regenerate the session after successful authentication.
            clear_failures(attempt)
            session.clear()
            session.permanent = True
            session["user_id"] = user[0]
            session["staff_key"] = user[3][-16:]
            session["show_intro"] = True  # play the post-login transition once

            flash(f"Welcome back, {user[1]}.", "success")

            if password == "Demo@12345":
                flash("This is the public demo password. Change it now.", "error")

            next_url = request.args.get("next", "")
            # Only a path on this site. Browsers drop tabs and newlines and read
            # "\\" as "/", so any of these could lead to another website.
            if (next_url.startswith("/") and not next_url.startswith("//")
                    and "\\" not in next_url
                    and not any(ord(char) < 32 for char in next_url)):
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

    # The patient portal has its own sign-in check (see portal.py).
    if request.blueprint == "portal":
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
                    SELECT user_id, full_name, username, role, password_hash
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

    # A password change ends older sessions.
    if user[4][-16:] != session.get("staff_key"):
        session.clear()
        flash("Please sign in again.", "error")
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
        "edit_user": {
            "POST": {"admin"}
        },
        "change_my_password": {
            "POST": {"admin"}
        },
        "toggle_user": {
            "POST": {"admin"}
        },
        "reset_user_password": {
            "POST": {"admin"}
        },
        "reject_result": {
            "POST": {"admin"}
        },
        "appointments": {
            "GET": {"admin", "receptionist"},
            "POST": {"admin", "receptionist"}
        },
        "settings": {
            "GET": {"admin"},
            "POST": {"admin"}
        },
        "appearance": {
            "GET": {"admin"},
            "POST": {"admin"}
        },
        "lab_timings": {
            "GET": {"admin"},
            "POST": {"admin"}
        },
        "staff_patient_photo": {
            "GET": view_roles
        },
        "doctor_photo": {
            "GET": view_roles
        },
        "payment_proof": {
            "GET": {"admin", "receptionist"}
        },
        "sample_receipt": {
            "GET": {"admin", "receptionist"}
        },
        "patient_access_code": {
            "POST": {"admin", "receptionist"}
        },
        "database_check": {
            "GET": {"admin"}
        },
        "test_management": {
            "GET": view_roles,
            "POST": {"admin"}
        },
        "import_tests": {
            "POST": {"admin"}
        },
        "edit_test": {
            "GET": all_roles,
            "POST": {"admin"}
        },
        "delete_test": {
            "POST": {"admin"}
        },
        "delete_user": {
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


@app.after_request
def send_notifications(response):
    """Runs after the page's database work has been saved."""
    if response.status_code >= 400:
        return response
    if g.get("new_patient"):
        notify(g.new_patient,
               f"Welcome to MEDLAB. Your Patient ID is {g.new_patient}.")

    sample_id = g.get("ready_sample")
    if (request.endpoint == "sample_status" and request.method == "POST"
            and "Report Ready" in request.form.values()):
        sample_id = request.view_args["sample_id"]
    if sample_id:
        try:
            with get_db_connection() as connection:
                row = connection.execute(
                    "SELECT patient_id FROM samples WHERE sample_id = %s "
                    "AND current_status = 'Report Ready'", (sample_id,)).fetchone()
            if row:
                notify(row[0], "MEDLAB: your report is ready. Please sign in to "
                               "the patient portal or contact the lab.")
        except Exception:
            app.logger.exception("Report notification failed.")
    return response


@app.context_processor
def inject_authenticated_user():
    return {
        "current_user": getattr(g, "current_user", None),
        "now_year": datetime.now().year
    }
