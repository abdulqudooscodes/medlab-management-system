from flask import render_template
from db import get_db_connection
from core import app
from chart_data import dashboard_data
from organ_scan import organ_scan
import dash_today  # registers dash_today() for the template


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
app.add_template_global(organ_scan)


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

    except Exception:
        app.logger.exception("Unable to load the dashboard.")
        return "Unable to load the dashboard. Please try again.", 500


def dashboard_charts(role):
    """Extra charts. Money figures are for the admin only."""
    with get_db_connection() as connection:
        def rows(sql):
            return connection.execute(sql).fetchall()
        if role == "admin":
            title, second = "Test value by month (PKR)", rows("""
                SELECT to_char(m, 'Mon'), COALESCE(SUM(st.price), 0)::int
                FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '5 months',
                                     date_trunc('month', CURRENT_DATE), INTERVAL '1 month') m
                LEFT JOIN samples s ON date_trunc('month', s.collection_date) = m
                  AND s.current_status NOT IN ('Rejected', 'Cancelled')
                LEFT JOIN sample_tests st ON st.sample_id = s.sample_id
                  AND st.test_status <> 'Cancelled'
                GROUP BY m ORDER BY m""")
        else:
            title, second = "", []
    return {"title": title, "second": second}


app.context_processor(lambda: {"dashboard_charts": dashboard_charts})

app.add_template_global(dashboard_data)


def lab_notes():
    """Counts for the notification bell in the top bar."""
    try:
        with get_db_connection() as connection:
            pending, ready, waiting, rejected = connection.execute("""
                SELECT
                  (SELECT COUNT(*) FROM sample_tests st
                   LEFT JOIN test_results tr ON tr.sample_test_id = st.sample_test_id
                   WHERE st.test_status <> 'Cancelled' AND tr.result_id IS NULL),
                  (SELECT COUNT(*) FROM samples WHERE current_status = 'Report Ready'),
                  (SELECT COUNT(*) FROM samples WHERE current_status = 'Registered'),
                  (SELECT COUNT(*) FROM samples WHERE current_status = 'Rejected')
            """).fetchone()
    except Exception:
        app.logger.exception("Unable to load notifications.")
        return []
    items = [("Pending test results", pending, "test_results", "#e0a030"),
             ("Reports ready", ready, "reports", "#22a58a"),
             ("Awaiting collection", waiting, "sample_management", "#3b6fe0"),
             ("Rejected samples", rejected, "sample_management", "#e5534b")]
    return [item for item in items if item[1]]


app.add_template_global(lab_notes)
