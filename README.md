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
- Result correction with a saved history
- Patient portal where patients view and download their own reports

## Workflow

Patient → Sample → Test Assignment → Processing → Result → Verification → PDF Report

## User Roles

| Role | Purpose |
|---|---|
| Admin | Full management, including users and tests |
| Receptionist | Front desk work such as patient registration |
| Technician | Laboratory work |
| Viewer | Read-only access |

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Database | PostgreSQL (psycopg) |
| Frontend | HTML, CSS, JavaScript |
| Reports | ReportLab |
| Server | Gunicorn (for deployment) |

## Code Layout

`app.py` starts the app, `core.py` creates it, and `views/` holds one file for each part of the lab. Upload all of them when deploying.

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

4. Create an empty PostgreSQL database (UTF8 encoding). The app creates its tables on start.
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
- Use a strong admin password before putting the app online.
- Protect patient data and keep regular backups.

## Online Deployment

- Set `PUBLIC_URL=https://your-domain` (used in password reset messages).
- Create the first admin: `flask --app app create-admin admin`.
- Open each test once (Edit) and save its unit and reference ranges.

- Set `SESSION_COOKIE_SECURE=True` (HTTPS only).
- Behind one hosting proxy, such as Render, set `TRUSTED_PROXIES=1`.

## Author

**Abdul Qudoos**, Digital Marketing & AI Specialist
