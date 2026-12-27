"""Database connections are kept open in a pool and reused (much faster)."""
from functools import lru_cache

from contextlib import contextmanager

import psycopg
from psycopg_pool import ConnectionPool

import clock
from config import Config


def _settings():
    return dict(host=Config.DB_HOST, port=Config.DB_PORT, dbname=Config.DB_NAME,
                user=Config.DB_USER, password=Config.DB_PASSWORD)


@lru_cache(maxsize=None)
def _pool():
    # Created on first use, so each server process gets its own pool.
    # "check" replaces connections that the database closed while idle.
    return ConnectionPool(kwargs=_settings(), min_size=1, max_size=5, max_idle=240,
                          timeout=20, check=ConnectionPool.check_connection, open=True)


@contextmanager
def get_db_connection():
    """Use as: with get_db_connection() as connection. Saves on success."""
    with _pool().connection() as connection:
        if getattr(connection, "lab_zone", None) != clock.zone():
            connection.execute("SELECT set_config('TimeZone', %s, false)", (clock.zone(),))
            connection.commit()
            connection.lab_zone = clock.zone()
        yield connection


def direct_connection():
    """A separate connection outside the pool (for database upgrades)."""
    return psycopg.connect(**_settings())
