from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from app import database, issues
from app.ingest import ingest


def report(name, method, user="", crashed="yes", release="1.0"):
    return f"""=== report {name} ===
time: 2026-11-02T09:23:00Z
release: {release}
user: {user}
device: Example
crashed: {crashed}

app.Error: Invalid draft version
    at app.{method}(File.kt:42)
    at app.Editor.update(Editor.kt:10)
""".encode()


class IssueTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        database.initialize(self.path)

    def load(self, data):
        ingest(self.path, "week.txt", BytesIO(data))
        with database.connect(self.path) as db:
            return {row["id"]: row for row in issues.summaries(db)}

    def test_status_transitions_and_cumulative_counts(self):
        a1 = report("r1", "Store.write", "u1")
        b1 = report("r3", "Sync.send", "u2").replace(b"Invalid draft", b"Invalid sync")
        weeks = [
            (a1, {1: "new"}),
            (report("r2", "Store.write", "u1") + b1, {1: "ongoing", 2: "new"}),
            (b1.replace(b"r3", b"r4"), {1: "quiet", 2: "ongoing"}),
            (report("r5", "Store.write", release="1.1"), {1: "back", 2: "quiet"}),
        ]
        for data, expected in weeks:
            rows = self.load(data)
            self.assertEqual({k: v["status"] for k, v in rows.items()}, expected)
        self.assertEqual(rows[1]["releases"], ["1.0", "1.1"])
        self.assertEqual(rows[1]["reports"], 3)
        self.assertEqual(rows[1]["users"], 1)
        self.assertEqual(rows[1]["weekly_reports"], 1)
        self.assertEqual(rows[1]["weekly_users"], 0)
        self.assertEqual(rows[2]["weekly_reports"], 0)

    def test_persisted_aliases_and_pagination(self):
        self.load(report("r1", "Store.write"))
        self.load(report("r2", "Cache.put", release="1.1"))
        database.initialize(self.path)
        rows = self.load(report("r3", "Cache.put", release="1.1"))
        self.assertEqual(rows[1]["reports"], 3)
        with database.connect(self.path) as db:
            pages = [issues.reports_for(db, 1, i, 1)[0] for i in range(1, 4)]
        self.assertEqual([p["report_id"] for p in pages], ["r3", "r2", "r1"])
        self.assertIn("after a move", pages[1]["reason"])
        self.assertIn("Exact", pages[0]["reason"])

    def test_web_detail_restart_and_reset(self):
        from fastapi.testclient import TestClient
        from app.main import create_app

        app = create_app(self.path)
        with TestClient(app) as client:
            content = b"".join(report(str(i), "Store.write") for i in range(26))
            page = client.post("/import", files={"file": ("w.txt", content)})
            self.assertIn("Store.write", page.text)
            self.assertIn("new", page.text)
        with TestClient(app) as client:
            detail = client.get("/issues/1?page=2")
            self.assertIn("Page 2 of 2", detail.text)
            self.assertEqual(detail.text.count("<details"), 1)
            self.assertEqual(client.get("/issues/1?page=3").status_code, 404)
            client.post("/reset", data={"confirm": "yes"})
            self.assertEqual(client.get("/issues/1").status_code, 404)

    def test_current_reach_beats_history_and_duplicate_users(self):
        self.load(b"".join(report(f"old{i}", "Old.run", f"u{i}") for i in range(10)))
        # Distinct errors keep the scenarios independent of fallback heuristics.
        noisy = b"".join(report(f"n{i}", "Sync.run", "one").replace(
            b"app.Error", b"app.SyncError") for i in range(5))
        broad = b"".join(report(f"b{i}", "Feed.run", f"u{i}", "no").replace(
            b"app.Error", b"app.FeedError") for i in range(2))
        anonymous = report("anon", "Other.run").replace(b"app.Error", b"app.OtherError")
        rows = self.load(noisy + broad + anonymous)
        self.assertEqual(list(rows), [3, 2, 4, 1])
        self.assertEqual(rows[2]["crash_users"], 1)
        self.assertEqual(rows[1]["status"], "quiet")
        self.assertEqual(rows[4]["weekly_users"], 0)

    def test_crashes_then_reports_then_id_break_reach_ties(self):
        def event(n, kind, crashed):
            return report(str(n), "Helper.run", "one", crashed).replace(
                b"app.Error", f"app.Error{kind}".encode())

        rows = self.load(event(1, "A", "no") + event(2, "A", "no") +
                         event(3, "B", "yes") + event(4, "C", "yes") +
                         event(5, "C", "yes") + event(6, "D", "yes"))
        self.assertEqual(list(rows), [3, 2, 4, 1])
        self.assertEqual(rows[3]["crash_users"], 1)

    def test_repeat_does_not_change_status_or_identity(self):
        data = report("r1", "Store.write")
        self.load(data)
        later = self.load(report("r2", "Store.write"))
        self.assertEqual(self.load(data), later)
        self.assertEqual(later[1]["status"], "ongoing")

    def test_filter_shows_only_returning_issue(self):
        from fastapi.testclient import TestClient
        from app.main import create_app

        self.load(report("r1", "Store.write"))
        self.load(report("r2", "Feed.show").replace(b"app.Error", b"app.FeedError"))
        self.load(report("r3", "Store.write"))
        with TestClient(create_app(self.path)) as client:
            page = client.get("/?status=back").text
            self.assertIn('href="/issues/1"', page)
            self.assertNotIn('href="/issues/2"', page)
