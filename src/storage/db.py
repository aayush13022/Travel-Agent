"""SQLite connection helpers and schema bootstrap."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

RUNS_SCHEMA = """
CREATE TABLE IF NOT EXISTS planning_runs (
    run_id     TEXT PRIMARY KEY,
    status     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_planning_runs_status
    ON planning_runs (status);

CREATE INDEX IF NOT EXISTS idx_planning_runs_created_at
    ON planning_runs (created_at);
"""

TRIPS_SCHEMA = """
CREATE TABLE IF NOT EXISTS trip_records (
    trip_id    TEXT PRIMARY KEY,
    user_id    TEXT,
    run_id     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    destination TEXT NOT NULL,
    payload    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_trip_records_user_id
    ON trip_records (user_id);

CREATE INDEX IF NOT EXISTS idx_trip_records_run_id
    ON trip_records (run_id);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    """Open a short-lived SQLite connection with WAL and sensible defaults."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        str(db_path),
        timeout=30.0,
        check_same_thread=False,
        isolation_level=None,  # autocommit; we manage transactions explicitly
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Context manager that always closes the connection."""
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def init_runs_db(db_path: Path) -> None:
    """Create the planning_runs schema if missing."""
    with connection(db_path) as conn:
        conn.executescript(RUNS_SCHEMA)


def init_trips_db(db_path: Path) -> None:
    """Create the trip_records schema if missing."""
    with connection(db_path) as conn:
        conn.executescript(TRIPS_SCHEMA)
