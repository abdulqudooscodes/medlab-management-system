import secrets

import click
from flask import (
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    g,
)
from werkzeug.security import check_password_hash, generate_password_hash
from security import clear_failures, is_locked, record_failure
from db import get_db_connection
from notify import intl_phone
from datetime import timedelta
from urllib.parse import quote
from core import app
from names import MESSAGE as ENGLISH_ONLY, clean_name, is_english_name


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
            "full_name": clean_name(request.form.get("full_name", "")),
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
        elif not is_english_name(form["full_name"]):
            error = ENGLISH_ONLY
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
                    SELECT full_name, username, role, is_active, user_id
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


@app.route("/users/<int:user_id>/toggle", methods=["POST"])
def toggle_user(user_id):

    if user_id == g.current_user["user_id"]:
        flash("You cannot deactivate your own account.", "error")
        return redirect(url_for("user_management"))

    try:
        with get_db_connection() as connection:
            changed = connection.execute(
                "UPDATE users SET is_active = NOT is_active WHERE user_id = %s",
                (user_id,)
            ).rowcount
        if changed:
            flash("Account status updated.", "success")
        else:
            flash("User not found.", "error")
    except Exception:
        app.logger.exception("Unable to change user status.")
        flash("Unable to update the account.", "error")

    return redirect(url_for("user_management"))


@app.route("/users/<int:user_id>/password", methods=["POST"])
def reset_user_password(user_id):

    password = request.form.get("password", "")

    if len(password) < 8:
        flash("Password must be at least 8 characters.", "error")
        return redirect(url_for("user_management"))

    try:
        password_hash = generate_password_hash(password)
        with get_db_connection() as connection:
            changed = connection.execute(
                "UPDATE users SET password_hash = %s WHERE user_id = %s",
                (password_hash, user_id)
            ).rowcount
        if changed:
            # Keep the admin signed in after changing their own password.
            if user_id == g.current_user["user_id"]:
                session["staff_key"] = password_hash[-16:]
            flash("Password updated.", "success")
        else:
            flash("User not found.", "error")
    except Exception:
        app.logger.exception("Unable to reset user password.")
        flash("Unable to update the password.", "error")

    return redirect(url_for("user_management"))


@app.route("/users/<int:user_id>/edit", methods=["POST"])
def edit_user(user_id):

    full_name = clean_name(request.form.get("full_name", ""))
    username = request.form.get("username", "").strip()
    role = request.form.get("role", "")
    # An admin cannot remove their own admin role.
    if user_id == g.current_user["user_id"]:
        role = g.current_user["role"]

    if (not full_name or not username or " " in username
            or len(full_name) > 120 or len(username) > 80
            or role not in STAFF_ROLES):
        flash("Enter a name, a username without spaces and a valid role.", "error")
        return redirect(url_for("user_management"))

    if not is_english_name(full_name):
        flash(ENGLISH_ONLY, "error")
        return redirect(url_for("user_management"))

    try:
        with get_db_connection() as connection:
            if connection.execute(
                    "SELECT 1 FROM users WHERE LOWER(username) = LOWER(%s) "
                    "AND user_id <> %s", (username, user_id)).fetchone():
                flash("This username already exists.", "error")
                return redirect(url_for("user_management"))
            changed = connection.execute(
                "UPDATE users SET full_name = %s, username = %s, role = %s "
                "WHERE user_id = %s",
                (full_name, username, role, user_id)).rowcount
        flash("User updated." if changed else "User not found.",
              "success" if changed else "error")
    except Exception:
        app.logger.exception("Unable to edit user.")
        flash("Unable to update the account.", "error")

    return redirect(url_for("user_management"))


@app.route("/settings/password", methods=["POST"])
def change_my_password():

    current = request.form.get("current_password", "")
    password = request.form.get("new_password", "")
    user_id = g.current_user["user_id"]
    key = ("password", user_id)

    if is_locked(key):
        flash("Too many failed attempts. Please try again in 15 minutes.", "error")
    elif len(password) < 8:
        flash("Password must be at least 8 characters.", "error")
    elif password != request.form.get("confirm_password", ""):
        flash("New passwords do not match.", "error")
    else:
        with get_db_connection() as connection:
            row = connection.execute(
                "SELECT password_hash FROM users WHERE user_id = %s",
                (user_id,)).fetchone()
            if check_password_hash(row[0], current):
                password_hash = generate_password_hash(password)
                connection.execute(
                    "UPDATE users SET password_hash = %s WHERE user_id = %s",
                    (password_hash, user_id))
                session["staff_key"] = password_hash[-16:]
                clear_failures(key)
                flash("Your password has been changed.", "success")
            else:
                record_failure(key)
                flash("Current password is incorrect.", "error")

    return redirect(url_for("settings"))


# =========================================
# PATIENT PORTAL ACCESS CODE
# =========================================

@app.route("/patients/<int:patient_id>/access-code", methods=["POST"])
def patient_access_code(patient_id):

    # No 0/O or 1/I/L, so the code is easy to read out.
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    code = "".join(secrets.choice(alphabet) for _ in range(8))

    try:
        with get_db_connection() as connection:
            connection.execute("""
                INSERT INTO patient_portal (patient_id, code_hash, code_expires_at)
                VALUES (%s, %s, CURRENT_TIMESTAMP + %s)
                ON CONFLICT (patient_id) DO UPDATE
                SET code_hash = EXCLUDED.code_hash,
                    code_expires_at = EXCLUDED.code_expires_at
            """, (patient_id, generate_password_hash(code), timedelta(days=7)))
            row = connection.execute(
                "SELECT phone FROM patients WHERE patient_id = %s",
                (patient_id,)).fetchone()

        phone = intl_phone(row and row[0])
        local = request.host.startswith(("localhost", "127.", "192.168."))
        link = url_for("portal.signup", _external=True,
                       _scheme="http" if local else "https")
        session["wa"] = {"id": patient_id, "url":
            f"https://wa.me/{phone}?text=" + quote(
                f"MEDLAB Patient Portal\nPatient ID: {patient_id}\n"
                f"Access code: {code} (valid 7 days)\n{link}")}
        flash(
            f"Patient ID: {patient_id} | Access code: {code} "
            "(valid for 7 days, shown only once).",
            "success"
        )
    except Exception:
        app.logger.exception("Unable to create an access code.")
        flash("Unable to create an access code.", "error")

    return redirect(url_for("edit_patient", patient_id=patient_id))


@app.route("/db-check")
def database_check():

    try:
        with get_db_connection():
            return "PostgreSQL Database Connected Successfully!"

    except Exception:
        app.logger.exception("Database check failed.")
        return "Database connection failed. See the server log.", 500

# =========================================
# TEST MANAGEMENT
# =========================================



@app.route("/users/<int:user_id>/delete", methods=["POST"])
def delete_user(user_id):
    if user_id == g.current_user["user_id"]:
        flash("You cannot delete your own account.", "error")
        return redirect(url_for("user_management"))
    try:
        with get_db_connection() as connection:
            connection.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
        flash("User deleted.", "success")
    except Exception as error:
        if getattr(error, "sqlstate", None) not in ("23503", "23514"):
            raise
        flash("This user has lab records. Deactivate the account instead.", "error")
    return redirect(url_for("user_management"))


@app.cli.command("create-admin")
@click.argument("username")
@click.password_option()
def create_admin(username, password):
    """Create an admin, or set a new password for an existing admin."""
    if len(password) < 8:
        raise click.ClickException("Password must be at least 8 characters.")
    with get_db_connection() as connection:
        row = connection.execute(
            "INSERT INTO users (full_name, username, password_hash, role) "
            "VALUES ('Admin', %s, %s, 'admin') ON CONFLICT (username) DO UPDATE "
            "SET password_hash = EXCLUDED.password_hash WHERE users.role = 'admin' "
            "RETURNING user_id",
            (username, generate_password_hash(password))).fetchone()
    if not row:
        raise click.ClickException("That username belongs to a non-admin account.")
    print("Admin password saved.")
