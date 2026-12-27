"""Limit on failed sign-in attempts, kept in the database.

It survives restarts and is shared by all server processes. If the database
cannot be reached, counts are kept in memory instead.
"""
import logging
import time

from db import get_db_connection

MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60

_memory = {}


def _run(work, fallback):
    try:
        with get_db_connection() as connection:
            return work(connection)
    except Exception:
        logging.getLogger("medlab").exception("Sign-in limit is using memory.")
        return fallback()


def is_locked(key, limit=MAX_FAILURES):
    name, cutoff = repr(key), time.time() - LOCK_SECONDS
    count = _run(
        lambda c: c.execute(
            "SELECT COUNT(*) FROM login_failures WHERE key = %s AND at > %s",
            (name, cutoff)).fetchone()[0],
        lambda: sum(at > cutoff for at in _memory.get(name, [])))
    return count >= limit


def record_failure(key):
    name, now = repr(key), time.time()

    def save(connection):
        connection.execute("DELETE FROM login_failures WHERE at <= %s",
                           (now - LOCK_SECONDS,))
        connection.execute("INSERT INTO login_failures (key, at) VALUES (%s, %s)",
                           (name, now))

    _run(save, lambda: _memory.setdefault(name, []).append(now))


def clear_failures(key):
    name = repr(key)
    _memory.pop(name, None)
    _run(lambda c: c.execute("DELETE FROM login_failures WHERE key = %s", (name,)),
         lambda: None)
