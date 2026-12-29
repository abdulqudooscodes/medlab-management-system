import csv
import io
from flask import render_template, request, redirect, url_for, flash
from db import get_db_connection
from decimal import Decimal, InvalidOperation
from core import app


def validate_test_form(form=None):

    form = request.form if form is None else form

    test_code = form.get(
        "test_code", ""
    ).strip().upper()

    test_name = form.get(
        "test_name", ""
    ).strip()

    description = form.get(
        "description", ""
    ).strip()

    price_input = form.get(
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

    defaults = {k: form.get(k, "").strip()
                for k in ("unit", "ref_male", "ref_female", "ref_child")}
    child_age = form.get("child_age", "").strip()
    if child_age and not (child_age.isdecimal() and 0 < int(child_age) <= 18):
        return None, "Child age limit must be from 1 to 18."
    if len(defaults["unit"]) > 40 or any(
            len(defaults[k]) > 80 for k in ("ref_male", "ref_female", "ref_child")):
        return None, "Unit or reference range is too long."

    return {
        **{k: v or None for k, v in defaults.items()},
        "child_age": int(child_age) if child_age else None,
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
                            price = %s,
                            unit = %s, ref_male = %s, ref_female = %s,
                            ref_child = %s, child_age = %s
                        WHERE test_id = %s
                    """, (
                        test_data["test_code"],
                        test_data["test_name"],
                        test_data["description"],
                        test_data["price"],
                        test_data["unit"],
                        test_data["ref_male"],
                        test_data["ref_female"],
                        test_data["ref_child"],
                        test_data["child_age"],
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
                        is_active, unit, ref_male, ref_female, ref_child, child_age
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


@app.route("/tests/<int:test_id>/delete", methods=["POST"])
def delete_test(test_id):
    used = False
    try:
        with get_db_connection() as connection:
            used = connection.execute(
                "SELECT 1 FROM appointments WHERE %s = ANY(test_ids) "
                "UNION ALL SELECT 1 FROM sample_tests WHERE test_id = %s",
                (test_id, test_id)).fetchone()
            if not used:
                connection.execute("DELETE FROM tests WHERE test_id = %s", (test_id,))
    except Exception:
        app.logger.exception("Unable to delete test %s.", test_id)
        used = True
    flash("This test is in use. Deactivate it instead." if used else "Test deleted.",
          "error" if used else "success")
    return redirect(url_for("test_management"))


# =========================================
# IMPORT LABORATORY TESTS FROM CSV (ADMIN)
# =========================================

# CSV column title (lower case) -> form field
IMPORT_COLUMNS = {
    "test code": "test_code", "test name": "test_name",
    "description": "description", "price (pkr)": "price", "price": "price",
    "status": "status", "unit": "unit",
    "reference range (male)": "ref_male", "reference range (female)": "ref_female",
    "reference range (child)": "ref_child", "child age": "child_age",
}
IMPORT_MAX_ROWS = 1000


def read_import_file(upload):
    """Returns (rows, error). Each row is (line number, {field: value})."""
    if not upload or not upload.filename.lower().endswith(".csv"):
        return None, "Please choose a CSV file."

    raw = upload.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")  # saved by Excel

    if "\x00" in text:
        return None, "This is not a valid CSV file."

    first_line = text.split("\n", 1)[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","

    try:
        lines = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except csv.Error:
        return None, "This CSV file could not be read."

    if not lines:
        return None, "The CSV file is empty."

    fields = [IMPORT_COLUMNS.get(title.strip().lower()) for title in lines[0]]
    missing = {"test_code", "test_name", "price"} - set(fields)
    if missing:
        return None, "The CSV needs these columns: Test Code, Test Name, Price (PKR)."

    rows = []
    for number, cells in enumerate(lines[1:], start=2):
        if not any(cell.strip() for cell in cells):
            continue
        row = {}
        for field, value in zip(fields, cells):
            value = value.strip()
            # Export adds ' before = + - @ so that Excel does not run formulas.
            if value[:1] == "'" and value[1:2] in ("=", "+", "-", "@"):
                value = value[1:]
            if field:
                row[field] = value
        if row.get("description") == "-":  # Export shows empty as -
            row["description"] = ""
        rows.append((number, row))

    if not rows:
        return None, "The CSV file has no tests in it."
    if len(rows) > IMPORT_MAX_ROWS:
        return None, f"Import at most {IMPORT_MAX_ROWS} tests at a time."
    return rows, None


@app.route("/tests/import", methods=["POST"])
def import_tests():

    rows, error = read_import_file(request.files.get("file"))
    if error:
        flash(error, "error")
        return redirect(url_for("test_management"))

    update_existing = request.form.get("update_existing") == "1"
    added = updated = skipped = 0
    problems = []

    try:
        with get_db_connection() as connection:
            for number, row in rows:
                data, error = validate_test_form(row)
                status = row.get("status", "").lower()
                if not error and status not in ("", "active", "inactive"):
                    error = "Status must be Active or Inactive."
                if error:
                    problems.append(f"Line {number}: {error}")
                    continue
                if status:
                    data["is_active"] = status == "active"

                try:
                    # One bad row is undone alone; the others are kept.
                    with connection.transaction():
                        existing = connection.execute(
                            "SELECT test_id FROM tests WHERE UPPER(test_code) = %s",
                            (data["test_code"],)).fetchone()

                        if existing and not update_existing:
                            skipped += 1
                            continue

                        # Only columns that are in the file are written, so an
                        # update does not erase units or reference ranges.
                        # Column names come from IMPORT_COLUMNS, not the file.
                        columns = [c for c in data if c in row or c == "is_active"]
                        values = [data[c] for c in columns]

                        if existing:
                            sets = ", ".join(f"{c} = %s" for c in columns)
                            connection.execute(
                                f"UPDATE tests SET {sets} WHERE test_id = %s",
                                values + [existing[0]])
                        else:
                            marks = ", ".join(["%s"] * len(columns))
                            connection.execute(
                                f"INSERT INTO tests ({', '.join(columns)}) "
                                f"VALUES ({marks})", values)

                    if existing:
                        updated += 1
                    else:
                        added += 1

                except Exception as error:
                    app.logger.exception("Test import failed on line %s.", number)
                    duplicate = getattr(error, "sqlstate", None) == "23505"
                    problems.append(
                        f"Line {number}: " + ("this code or name already exists."
                                              if duplicate else "could not be saved."))

    except Exception:
        app.logger.exception("Unable to import laboratory tests.")
        flash("Unable to import tests. Please try again.", "error")
        return redirect(url_for("test_management"))

    flash(f"Import finished: {added} added, {updated} updated, "
          f"{skipped} already existing skipped, {len(problems)} failed.",
          "success" if added or updated or not problems else "error")
    if problems:
        more = f" (and {len(problems) - 5} more)" if len(problems) > 5 else ""
        flash(" | ".join(problems[:5]) + more, "error")

    return redirect(url_for("test_management"))
