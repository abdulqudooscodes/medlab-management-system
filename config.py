import os
from dotenv import load_dotenv

load_dotenv()


class Config:

    # =========================================
    # FLASK SECURITY
    # =========================================

    SECRET_KEY = os.getenv("SECRET_KEY")

    if not SECRET_KEY:
        raise RuntimeError(
            "SECRET_KEY is missing. Please configure it in your .env file."
        )

    # =========================================
    # DATABASE CONFIGURATION
    # =========================================

    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "5432")
    DB_NAME = os.getenv("DB_NAME")
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")

    # =========================================
    # SESSION SECURITY
    # =========================================

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    SESSION_COOKIE_SECURE = (
        os.getenv("SESSION_COOKIE_SECURE", os.getenv("RENDER", "False")).lower() == "true"
    )

    PERMANENT_SESSION_LIFETIME = 1800

    # =========================================
    # APPLICATION SECURITY
    # =========================================

    MAX_CONTENT_LENGTH = 16 * 1024 * 1024