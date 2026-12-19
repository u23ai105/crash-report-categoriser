"""Check the supplied four-week fixture in a fresh temporary database."""

import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from app import database
from app.ingest import ingest


# Regression snapshots, not ground truth for the unlabelled files.
EXPECTED = [
    # added, duplicate, invalid, new, ongoing, back, quiet
    (5525, 54, 19, 38, 0, 0, 0),
    (6275, 71, 19, 3, 37, 0, 1),
    (6272, 52, 19, 1, 38, 1, 2),
    (6338, 76, 19, 0, 37, 0, 5),
]


def verify(folder: Path, path: Path):
    database.initialize(path)
    for week, expected in enumerate(EXPECTED, 1):
        file = folder / f"reports-week{week}.txt"
        start = perf_counter()
        with file.open("rb") as stream:
            summary = ingest(path, file.name, stream)
        imported = perf_counter()
        view = database.dashboard(path)
        loaded = perf_counter()
        rows = view["issues"]
        statuses = Counter(row["status"] for row in rows)
        observed = (summary.added, summary.duplicates, summary.invalid,
                    *(statuses[k] for k in ("new", "ongoing", "back", "quiet")))
        if observed != expected:
            raise AssertionError(f"Week {week} expected {expected}, observed {observed}")
        if sum(row["reports"] for row in rows) != view["totals"]["reports"]:
            raise AssertionError("Unassigned reports")
        order = [(r["weekly_users"], r["crash_users"], r["weekly_reports"], -r["id"])
                 for r in rows]
        if order != sorted(order, reverse=True):
            raise AssertionError("Incorrect ranking")
        print(f"Week {week} | {len(rows)} issues | import {imported-start:.3f}s | "
              f"dashboard {loaded-imported:.3f}s | {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    with TemporaryDirectory() as temp:
        verify(parser.parse_args().folder, Path(temp) / "fixture.sqlite3")
