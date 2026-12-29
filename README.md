<div align="center">

# 🧪 MEDLAB

### Medical Laboratory Management System

A web application that manages a medical laboratory's daily workflow, from patient registration and sample tracking to verified test reports and a self-service patient portal.

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Render](https://img.shields.io/badge/Deployed_on-Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)

[**🌐 Live Demo**](https://medlab-management-system.onrender.com) · [**▶️ Video Demo**](#-video-demo)

</div>

---

## 🎬 Video Demo

<!-- Replace VIDEO_ID (2 places) with the ID from your YouTube link: youtube.com/watch?v=VIDEO_ID -->
<div align="center">

[![Watch the MEDLAB demo](https://img.youtube.com/vi/VIDEO_ID/maxresdefault.jpg)](https://www.youtube.com/watch?v=VIDEO_ID)

*Click the thumbnail to watch the project walkthrough.*

</div>

---

## ✨ Features

### 🏥 Laboratory Staff
- **Dashboard** with key figures, charts and an interactive organ-wise test view
- **Patient management** for registration and records
- **Sample management** with status tracking from collection to delivery
- **Test results** with verification before release
- **PDF reports**
- **Appointments** and **lab timings**
- **User management** and **system settings**

### 🧑‍⚕️ Patient Portal
- Online registration, or account activation with a lab-issued access code
- Secure sign-in and password reset by email or SMS (when configured)
- View and download **only their own** verified reports
- Book appointments
- Add or change a profile picture

---

## 🔒 Security

- Passwords and access codes are stored as hashes
- Temporary lockout after repeated failed sign-in attempts
- Access codes and reset codes expire
- Patients see a result only after it has been verified and released

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Database | PostgreSQL (Neon in production) |
| Frontend | HTML, CSS, JavaScript, Jinja2 |
| Hosting | Render |

---

## 🔄 Workflow

```mermaid
flowchart LR
    A[Patient Registration] --> B[Sample Collection]
    B --> C[Testing]
    C --> D[Result Verification]
    D --> E[Report Ready]
    E --> F[Delivered]
```

---

## 🚀 Getting Started

### Prerequisites
- Python 3
- PostgreSQL
- Git

### Installation (Windows PowerShell)

```powershell
git clone https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
cd YOUR_REPOSITORY

python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a PostgreSQL database named `medical_lab_db`, add your connection settings, then start the app:

```powershell
python app.py
```

Missing database tables are created automatically at startup.

### Optional Environment Variables

| Variable | Purpose |
|---|---|
| `AUTO_MIGRATE` | Set to `0` to turn off automatic database updates |
| `PUBLIC_URL` | Public address used in password reset messages |
| `SMS_URL` | SMS gateway address |

---

## 👨‍💻 Author

**Abdul Qudoos**
Digital Marketing & AI Specialist · [Digital Store Experts](mailto:digitalstoreexperts@gmail.com)

---

<div align="center">

⭐ If you find this project useful, please give it a star.

</div>
