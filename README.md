# MEDLAB: Medical Laboratory Management System

A web application that manages a medical laboratory's workflow, from patient registration to the final PDF report. Built with Flask and PostgreSQL.

## Features

- Patient registration and records
- Test management
- Sample registration, status updates and tracking
- Test assignment and processing
- Result entry and verification
- PDF report download
- User management with role-based access

## Workflow

Patient → Sample → Test Assignment → Processing → Result → Verification → PDF Report

## User Roles

| Role | Purpose |
|---|---|
| Admin | Full management, including users and tests |
| Receptionist | Front desk work such as patient registration |
| Technician | Laboratory work |
| Viewer | Read-only access for demonstrations |

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Database | PostgreSQL (psycopg) |
| Frontend | HTML, CSS, JavaScript |
| Reports | ReportLab |
| Server | Gunicorn (for deployment) |

## Run Locally

1. Clone the repository and open its folder.
2. Create and activate a virtual environment (Windows PowerShell):

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. Install the dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

4. Create a PostgreSQL database, then run `database/schema.sql`. For sample data in a new, empty database, also run `database/demo_data.sql`.
5. Create a `.env` file in the project folder:

   ```env
   SECRET_KEY=your-long-random-text
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=your_database
   DB_USER=your_user
   DB_PASSWORD=your_password
   ```

6. Start the app:

   ```powershell
   python app.py
   ```

## Security Notes

- Never commit the `.env` file.
- Change or disable the demo admin account before putting the app online.
- Use only fictional data in public demonstrations.

## Author

**Abdul Qudoos**, BS Data Science, The Islamia University of Bahawalpur