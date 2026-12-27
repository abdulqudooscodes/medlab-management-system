from flask import render_template, request, redirect, url_for, flash, g
from db import get_db_connection
from datetime import datetime
from core import app
from names import MESSAGE as ENGLISH_ONLY, clean_name, is_english_name


# =========================================
# PATIENT MANAGEMENT - VALIDATION & SECURITY
# =========================================

def validate_patient_form():

    import re

    full_name = clean_name(request.form.get("full_name", ""))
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

    if not is_english_name(full_name):
        return None, ENGLISH_ONLY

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
                    
                        RETURNING patient_id
                    """, (
                        patient_data["full_name"],
                        patient_data["date_of_birth"],
                        patient_data["gender"],
                        patient_data["phone"],
                        patient_data["email"],
                        patient_data["address"]
                    ))
                    g.new_patient = cursor.fetchone()[0]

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

                cursor.execute(
                    "SELECT EXISTS (SELECT 1 FROM appointments "
                    "WHERE patient_id = %s)", (patient_id,))

                if cursor.fetchone()[0]:
                    flash(
                        "This patient cannot be deleted because appointment "
                        "records are linked to this patient.",
                        "error"
                    )
                    return redirect(url_for("patients"))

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
