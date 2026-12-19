"""SQLite storage for one local crash-report workspace."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from . import issues

SCHEMA = """
CREATE TABLE IF NOT EXISTS imports (
    week INTEGER PRIMARY KEY,
    filename TEXT NOT NULL,
    digest TEXT NOT NULL UNIQUE,
    added INTEGER NOT NULL DEFAULT 0,
    duplicates INTEGER NOT NULL DEFAULT 0,
    invalid INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reports (
    report_id TEXT PRIMARY KEY NOT NULL,
    week INTEGER NOT NULL REFERENCES imports(week) ON DELETE CASCADE,
    occurred_at TEXT NOT NULL,
    release TEXT NOT NULL,
    user_id TEXT,
    device TEXT NOT NULL,
    crashed INTEGER NOT NULL CHECK (crashed IN (0, 1)),
    trace TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reports_by_week ON reports(week, occurred_at);
"""


@contextmanager
def connect(path: Path):
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        db.executescript(SCHEMA + issues.SCHEMA)


def reset(path: Path):
    with connect(path) as db:
        db.execute("DELETE FROM imports")
        db.execute("DELETE FROM issues")


def dashboard(path: Path):
    with connect(path) as db:
        db.execute("BEGIN")
        history = db.execute("SELECT * FROM imports ORDER BY week DESC").fetchall()
        totals = db.execute("""
            SELECT COUNT(*) AS reports, COUNT(DISTINCT user_id) AS users,
                   COUNT(DISTINCT release) AS releases FROM reports
        """).fetchone()
        recent = db.execute("""
            SELECT report_id, occurred_at, release, crashed, trace
            FROM reports WHERE week = (SELECT MAX(week) FROM imports)
            ORDER BY occurred_at DESC, report_id DESC LIMIT 5
        """).fetchall()
        return dict(history=history, totals=totals, recent=recent, issues=issues.summaries(db))
