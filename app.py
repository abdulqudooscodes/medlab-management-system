"""Starts MEDLAB. The pages are in the views folder."""
import auto_migrate
from portal import create_portal
from appointments import add_staff_routes
from settings import add_settings_routes
from appearance import add_appearance_routes
from core import app
from people import add_people
from views.reports import build_report_pdf
# Importing a module adds its pages to the app.
from views import (
    auth,
    dashboard,
    patients,
    users,
    lab_tests,
    samples,
    testing,
    verification,
    reports,
)  # noqa: F401

app.register_blueprint(create_portal(build_report_pdf))
add_staff_routes(app)
add_settings_routes(app)
add_appearance_routes(app)
add_people(app)
auto_migrate.run()


if __name__ == "__main__":
    app.run(debug=False)
