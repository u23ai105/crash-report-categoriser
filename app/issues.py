"""Persist issue identities and compute the lifecycle relative to the last import."""

import json
import sqlite3
from dataclasses import asdict

from .grouping import Matcher, Signature, signature

SCHEMA = """
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS signatures (
    id INTEGER PRIMARY KEY,
    issue_id INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    features TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS assignments (
    report_id TEXT PRIMARY KEY REFERENCES reports(report_id) ON DELETE CASCADE,
    signature_id INTEGER NOT NULL REFERENCES signatures(id) ON DELETE CASCADE,
    reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS signatures_by_issue ON signatures(issue_id);
CREATE INDEX IF NOT EXISTS assignments_by_signature ON assignments(signature_id);
"""


def assign_unmatched(db: sqlite3.Connection, *, week: int | None = None):
    """Run inside the import transaction. A missing week backfills earlier imports."""
    matcher = Matcher(all_variants=False)
    ids = {}
    for row in db.execute("SELECT * FROM signatures ORDER BY id"):
        data = json.loads(row["features"])
        key = Signature(data["error"], data["message"], tuple(data["frames"]))
        matcher.remember(key, row["issue_id"])
        ids[key] = row["id"]

    query = """
        SELECT report_id, trace FROM reports AS r
        WHERE NOT EXISTS (SELECT 1 FROM assignments AS a WHERE a.report_id=r.report_id)
    """
    args = ()
    if week is not None:
        query += " AND week=?"
        args = (week,)
    for row in db.execute(query + " ORDER BY r.rowid", args):
        key = signature(row["trace"])
        match = matcher.assign(key)
        if key not in ids:
            db.execute("INSERT INTO issues(id,title) VALUES (?,?) ON CONFLICT(id) DO NOTHING",
                       (match.issue_id, key.title))
            ids[key] = db.execute(
                "INSERT INTO signatures(issue_id, features) VALUES (?, ?)",
                (match.issue_id, json.dumps(asdict(key))),
            ).lastrowid
        db.execute("INSERT INTO assignments(report_id, signature_id, reason) VALUES (?, ?, ?)",
                   (row["report_id"], ids[key], match.reason))


def summaries(db: sqlite3.Connection) -> list[dict]:
    """Lifetime statistics and separate weekly impact counts, computed in one snapshot."""
    rows = db.execute("""
        WITH clock AS (SELECT max(week) AS current_week FROM imports)
        SELECT i.id, i.title, COUNT(*) AS reports, COUNT(DISTINCT user_id) AS users,
               MIN(occurred_at) AS first_at, MAX(occurred_at) AS last_at,
               json_group_array(DISTINCT release) AS releases,
               COUNT(*) FILTER (WHERE week=current_week) AS weekly_reports,
               COUNT(DISTINCT user_id) FILTER (WHERE week=current_week) AS weekly_users,
               COUNT(DISTINCT user_id) FILTER (WHERE week=current_week AND crashed) AS crash_users,
               CASE
                 WHEN MAX(week)<current_week THEN 'quiet'
                 WHEN MIN(week)=current_week THEN 'new'
                 WHEN MAX(week=current_week-1) THEN 'ongoing'
                 ELSE 'back'
               END AS status
        FROM reports JOIN assignments USING(report_id)
        JOIN signatures s ON s.id=assignments.signature_id
        JOIN issues i ON i.id=s.issue_id CROSS JOIN clock
        GROUP BY i.id
        ORDER BY weekly_users DESC, crash_users DESC, weekly_reports DESC, i.id ASC
    """)
    return [dict(row) | {"releases": sorted(json.loads(row["releases"]))} for row in rows]


def reports_for(db: sqlite3.Connection, issue_id: int, page: int, size: int):
    return db.execute("""
        SELECT r.*, a.reason FROM signatures s JOIN assignments a ON a.signature_id=s.id
        JOIN reports r USING(report_id) WHERE s.issue_id=?
        ORDER BY r.occurred_at DESC, r.week DESC, r.report_id LIMIT ? OFFSET ?
    """, (issue_id, size, (page - 1) * size)).fetchall()
