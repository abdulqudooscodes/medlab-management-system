"""Creates any missing tables when the app starts. Nothing is deleted."""
import logging
import os
from pathlib import Path

from db import direct_connection

FILES = ["schema", "migrate_v2", "migrate_v3", "migrate_v4", "migrate_v5", "migrate_v6", "migrate_v7", "migrate_v8", "migrate_v9", "migrate_v10", "migrate_v11", "migrate_v12"]


def run():
    if os.getenv("AUTO_MIGRATE", "1") != "1":
        return
    folder = Path(__file__).parent / "database"
    try:
        with direct_connection() as connection:
            connection.autocommit = True
            connection.execute("SELECT pg_advisory_lock(724001)")  # one worker at a time
            try:
                for name in FILES:
                    connection.execute((folder / f"{name}.sql").read_text(encoding="utf-8"))
            finally:
                if not connection.closed:
                    connection.execute("ROLLBACK")
                    connection.execute("SELECT pg_advisory_unlock(724001)")
        logging.getLogger("medlab").warning("Database is up to date.")
    except Exception:
        logging.getLogger("medlab").exception("DATABASE UPDATE FAILED. Check the lines below.")
