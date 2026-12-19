"""One transaction per file. A repeated file does not create a new week."""

from dataclasses import astuple, dataclass
from hashlib import file_digest
from io import TextIOWrapper
from pathlib import Path
from typing import BinaryIO

from .database import connect
from .issues import assign_unmatched
from .parser import parse_reports


@dataclass(frozen=True)
class Summary:
    week: int | None
    added: int
    duplicates: int
    invalid: int
    repeated: bool = False


def ingest(path: Path, filename: str, file: BinaryIO, *,
           all_variants: bool | None = None) -> Summary:
    digest = file_digest(file, "sha256").hexdigest()
    file.seek(0)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT * FROM imports WHERE digest = ?", (digest,)).fetchone()
        if previous:
            return Summary(previous["week"], 0, previous["added"] + previous["duplicates"],
                           previous["invalid"], repeated=True)

        week = db.execute("INSERT INTO imports(filename, digest) VALUES (?, ?)",
                          (filename, digest)).lastrowid
        added = duplicates = invalid = 0
        text = TextIOWrapper(file, encoding="utf-8-sig", errors="replace")
        try:
            for report in parse_reports(text):
                if report is None:
                    invalid += 1
                    continue
                result = db.execute("""
                    INSERT INTO reports(report_id, occurred_at, release, user_id, device,
                                        crashed, trace, week)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(report_id) DO NOTHING
                """, (*astuple(report), week))
                if result.rowcount:
                    added += 1
                else:
                    duplicates += 1
        finally:
            text.detach()  # The caller owns the uploaded file.
        if not (added or duplicates or invalid):
            db.rollback()
            return Summary(None, 0, 0, 0)
        if all_variants is not None:
            assign_unmatched(db, week=week, all_variants=all_variants)
        db.execute("UPDATE imports SET added=?, duplicates=?, invalid=? WHERE week=?",
                   (added, duplicates, invalid, week))
        return Summary(week, added, duplicates, invalid)
