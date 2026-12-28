import os
from flask import render_template, redirect, url_for, flash, send_file, abort
from werkzeug.exceptions import HTTPException
import clock
from flags import result_flag
from reportlab.graphics.barcode import code128
from panels import rows as panel_rows, readable
from db import get_db_connection
from settings import load as lab_settings
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from core import app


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
                    AND s.current_status NOT IN ('Rejected', 'Cancelled')

                    ORDER BY
                        tr.verified_at DESC,
                        tr.result_id DESC;

                """)

                verified_reports = cursor.fetchall()
                verified_reports = [(*r[:4], readable(r[4]), *r[5:]) for r in verified_reports]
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

# A unit written after the range: %, mg/dL, x10^3/uL and so on.
ALL_STATUSES_FOR_STAFF = [
    "Registered", "Collected", "Received at Laboratory", "Under Testing",
    "Testing Completed", "Report Ready", "Delivered"
]


@app.route("/reports/download/<int:result_id>")
def download_report(result_id):
    return build_report_pdf(result_id)


def build_report_pdf(result_id, patient_id=None,
                     statuses=ALL_STATUSES_FOR_STAFF, back="reports"):
    """Build the PDF. Rejected and cancelled samples are never included.

    patient_id limits the download to that patient's own report.
    """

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
                      AND s.current_status = ANY(%s)
                      AND (%s::int IS NULL OR s.patient_id = %s::int)

                    LIMIT 1;

                """, (result_id, statuses, patient_id, patient_id))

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
                          AND s.current_status = ANY(%s)
                        ORDER BY s.collection_date DESC, s.sample_id DESC, t.test_name;
                    """, (result_id, statuses))

                    history = cursor.fetchall()

                    # Tests of the printed samples that are not verified yet
                    cursor.execute("""
                        SELECT s.sample_code, t.test_name
                        FROM sample_tests st
                        JOIN samples s ON s.sample_id = st.sample_id
                        JOIN tests t ON t.test_id = st.test_id
                        LEFT JOIN test_results tr
                            ON tr.sample_test_id = st.sample_test_id
                        WHERE s.sample_code = ANY(%s)
                          AND st.test_status <> 'Cancelled'
                          AND (st.test_status <> 'Completed'
                               OR tr.verified_at IS NULL)
                        ORDER BY s.sample_code, t.test_name
                    """, ([row[0] for row in history],))
                    pending = cursor.fetchall()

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

        navy = colors.HexColor("#102b35")
        teal = colors.HexColor("#296e70")
        tint = colors.HexColor("#F1F6F8")
        ink = colors.HexColor("#1c282c")
        gray = colors.HexColor("#406f70")
        line = colors.HexColor("#cddbd7")

        def style(name, size=9.5, color=ink, bold=False, align=0):
            return ParagraphStyle(
                name, fontName="Helvetica-Bold" if bold else "Helvetica",
                fontSize=size, leading=size * 1.4,
                textColor=color, alignment=align
            )

        label = style("label", 8, gray)
        body = style("body")
        strong = style("strong", bold=True)
        head = style("head", 8, navy, True)

        def p(text, st=body):
            text = "-" if text in (None, "") else str(text)
            return Paragraph(escape(text).replace("\n", "<br/>"), st)

        def badge(mark, value, ref):
            if mark:
                pill = style("flag", 8, colors.white, True, 1)
                pill.backColor = pill.borderColor = colors.HexColor("#B91C1C")
                pill.borderRadius, pill.borderPadding, pill.borderWidth = 7, 2, 0.5
                return Paragraph(mark, pill)
            # NORMAL only when a number was really compared with a range.
            normal = (any(c.isdigit() for c in str(value)) and any(c.isdigit() for c in str(ref))
                      and result_flag(value, ref, gender) == "")
            return Paragraph("NORMAL" if normal else "",
                             style("ok", 8, colors.HexColor("#296e70"), True, 1))

        def stamp(moment):
            return moment.strftime("%d %b %Y, %I:%M %p") if moment else "-"

        birth = "-"
        if dob:
            on = (verified_at or clock.now()).date()
            age = on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
            birth = f"{dob.strftime('%d %b %Y')} ({age} years)"

        report_patient_id = history[0][10]
        latest = max(row[8] for row in history)

        # Patient details, two columns
        details = Table(
            [
                [p("Patient Name", label), p(patient_name, strong),
                 p("Patient ID", label), p(report_patient_id, strong)],
                [p("Date of Birth", label), p(birth),
                 p("Total Tests", label), p(len(history))],
                [p("Gender", label), p(gender),
                 p("Last Verified", label), p(stamp(latest))],
                [p("Phone", label), p(phone),
                 p("Printed On", label), p(stamp(clock.now()))],
            ],
            colWidths=[width * w for w in (0.15, 0.37, 0.14, 0.34)]
        )
        details.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), tint),
            ("LINEBEFORE", (0, 0), (0, -1), 3, teal),
            ("LINEBEFORE", (2, 0), (2, -1), 0.6, line),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, 0), 10),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
        ]))

        samples = {}
        for row in history:
            samples.setdefault(row[0], []).append(row)

        elements = [details, Spacer(1, 18)]
        flagged = 0

        for code, rows in samples.items():
            table_rows = [
                [p(f"Sample: {code}  |  {rows[0][1]}  |  Collected: {stamp(rows[0][2])}",
                   style("bar", 9, colors.white, True)), "", "", "", ""],
                [p("TEST", head), p("RESULT", head), p("UNIT", head),
                 p("REFERENCE RANGE", head), p("FLAG", head)],
            ]

            marked, titles = [], []
            for row in rows:
                flag = result_flag(row[4], row[6], gender)
                flag = flag if flag in ("HIGH", "LOW") else ""
                flagged += bool(flag)
                name = [p(row[3], strong)]
                if row[7]:
                    name.append(p(f"Remarks: {row[7]}", label))
                parts = panel_rows(row[4], gender)
                if parts is not None:
                    titles.append(len(table_rows))
                    table_rows.append([name, "", "", "", ""])
                    for part, value, unit, ref, mark in parts:
                        flagged += bool(mark)
                        if mark:
                            marked.append(len(table_rows))
                        table_rows.append([
                            p(part), p(value, style("value", 10.5, colors.HexColor("#B91C1C") if mark else navy, True)),
                            p(unit), p(ref),
                            badge(mark, value, ref),
                        ])
                    continue
                if flag:
                    marked.append(len(table_rows))
                table_rows.append([
                    name,
                    p(row[4], style("value", 10.5, colors.HexColor("#B91C1C") if flag else navy, True)),
                    p(row[5]),
                    p(row[6]),
                    badge(flag, row[4], row[6]),
                ])

            verifiers = ", ".join(sorted({row[9] or "Unknown" for row in rows}))
            table_rows.append(
                [p(f"Verified by: {verifiers}", label), "", "", "", ""]
            )

            table = Table(
                table_rows,
                colWidths=[width * w for w in (0.33, 0.21, 0.11, 0.22, 0.13)],
                repeatRows=2, splitInRow=1
            )
            looks = [
                ("SPAN", (0, 0), (-1, 0)),
                ("SPAN", (0, -1), (-1, -1)),
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("BACKGROUND", (0, 1), (-1, 1), tint),
                ("LINEBELOW", (0, 1), (-1, 1), 1.2, teal),
                ("LINEBELOW", (0, 2), (-1, -2), 0.4, line),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
            for i in titles:
                looks += [("SPAN", (0, i), (-1, i)), ("TOPPADDING", (0, i), (-1, i), 10)]
            for i in marked:
                looks += [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FEF2F2"))]
            table.setStyle(TableStyle(looks))
            elements += [table, Spacer(1, 16)]

        summary = f"{len(history)} verified test(s), {len(samples)} sample(s)."
        if flagged:
            summary += f" {flagged} result(s) marked outside the reference range."

        if pending:
            waiting = ", ".join(f"{name} ({code})" for code, name in pending)
            elements += [p(f"Partial report. Still pending: {waiting}", strong),
                         Spacer(1, 6)]

        elements += [
            Table([[p(summary, strong)]], colWidths=[width], style=[
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFBEB" if flagged else "#eff7f4")),
                ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#D97706" if flagged else "#296e70")),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]),
            Spacer(1, 6),
            p("Flags are shown only where the result and reference range are numeric. "
              "Please discuss these results with your doctor.", label),
            Spacer(1, 14),
            Spacer(1, 30),
            Table([[p("Lab technologist", style("sign", 8, gray, False, 1)), "",
                    p("Pathologist", style("sign", 8, gray, False, 1))]],
                  colWidths=[width * 0.30, width * 0.40, width * 0.30],
                  style=[("LINEABOVE", (0, 0), (0, 0), 0.8, ink),
                         ("LINEABOVE", (2, 0), (2, 0), 0.8, ink)]),
            Spacer(1, 10),
            p("End of report", style("end", 8, gray, False, 1)),
        ]

        logo = os.path.join(app.static_folder, "images", "medlab_logo_mark.png")

        def draw_page(canvas, doc):
            canvas.saveState()
            top = page_height - 28

            canvas.setFillColor(navy)
            canvas.rect(0, page_height - 98, page_width, 98, stroke=0, fill=1)
            canvas.setFillColor(teal)
            canvas.rect(0, page_height - 102, page_width, 4, stroke=0, fill=1)
            if os.path.exists(logo):
                canvas.drawImage(
                    logo, margin, top - 48, width=48, height=48,
                    preserveAspectRatio=True, mask="auto"
                )

            canvas.setFillColor(colors.white)
            canvas.setFont("Helvetica-Bold", 22)
            canvas.drawString(margin + 62, top - 23, lab_settings()["lab_name"][:28])
            canvas.setFont("Helvetica", 9)
            canvas.drawString(margin + 62, top - 40, lab_settings()["report_subtitle"][:60])
            canvas.setFont("Helvetica-Bold", 13)
            canvas.drawRightString(page_width - margin, top - 20, "PATIENT REPORT")
            canvas.setFont("Helvetica", 9)
            canvas.drawRightString(page_width - margin, top - 37,
                                   "Partial: results pending" if pending else "Verified report")
            if len(samples) == 1:
                bars = code128.Code128(next(iter(samples)), barHeight=16, barWidth=0.7)
                left = page_width - margin - bars.width
                canvas.setFillColor(colors.white)
                canvas.roundRect(left, top - 63, bars.width, 20, 3, stroke=0, fill=1)
                canvas.setFillColor(colors.black)
                bars.drawOn(canvas, left, top - 61)

            canvas.setStrokeColor(line)
            canvas.setLineWidth(0.8)
            canvas.line(margin, 50, page_width - margin, 50)
            canvas.setFillColor(gray)
            canvas.setFont("Helvetica", 8)
            canvas.drawString(margin, 36, f"{lab_settings()['lab_name']} | {lab_settings()['report_footer']}"[:90])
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

        return redirect(url_for(back))
