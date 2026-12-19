from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import database
from app.ingest import Summary, ingest
from app.main import create_app
from app.parser import parse_reports


def record(rid="a", user=""):
    return f"""=== report {rid} ===
device: test phone
crashed: no
time: 2026-11-02T03:30:00+03:30
{user}
release : 1.2

java.io.IOException: <script>test()</script>
    at example.Reader.open(Reader.kt:2)
"""


class ParserTests(TestCase):
    def test_reordered_fields_optional_user_and_crlf(self):
        report, = parse_reports(record().replace("\n", "\r\n").splitlines(True))
        self.assertIsNone(report.user_id)
        self.assertFalse(report.crashed)
        self.assertEqual(report.occurred_at, "2026-11-02T00:00:00.000000+00:00")

    def test_bad_records_do_not_consume_next_header(self):
        for bad in ["=== report a ===", "time: 2026-11-02T03:30:00+03:30",
                    "test phone", "1.2", "no", "at example.Reader.open(Reader.kt:2)",
                    "java.io.IOException: <script>test()</script>"]:
            with self.subTest(bad=bad):
                malformed = record().replace(bad, "=== report ===" if bad.startswith("=") else "")
                invalid, good = parse_reports((malformed + record("b")).splitlines(True))
                self.assertIsNone(invalid)
                self.assertEqual(good.report_id, "b")


class ImportTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        database.initialize(self.path)

    def load(self, text, name="weekly.txt"):
        return ingest(self.path, name, BytesIO(text.encode()))

    def test_validation_precedes_deduplication_and_invalid_ids_are_reusable(self):
        bad = record().replace("crashed: no", "crashed: unknown")
        self.assertEqual(self.load(bad + record() + bad + record()), Summary(1, 1, 1, 2))
        self.assertEqual(self.load(record() + record("b")), Summary(2, 1, 1, 0))

    def test_identical_bytes_with_another_filename_after_restart(self):
        text = record() * 2 + "=== report ===\n"
        self.load(text)
        database.initialize(self.path)
        self.assertEqual(self.load(text, "other.txt"), Summary(1, 0, 2, 1, repeated=True))
        self.assertEqual(self.load(record("b")).week, 2)

    def test_failed_import_rolls_back_reports_and_week(self):
        def broken_reader(lines):
            yield from parse_reports(lines)
            raise OSError("read failed")
        with patch("app.ingest.parse_reports", broken_reader), self.assertRaises(OSError):
            self.load(record())
        self.assertEqual(self.load(record()), Summary(1, 1, 0, 0))

    def test_browser_flow(self):
        with TestClient(create_app(self.path)) as client:
            self.assertIn("No weeks imported", client.get("/").text)
            empty = client.post("/import", files={"file": ("other", b"not a report")})
            self.assertIn("No report headers", empty.text)
            data = {"file": ("one.txt", record().encode())}
            page = client.post("/import", files=data)
            self.assertEqual(page.status_code, 200)
            self.assertIn("&lt;script&gt;", client.get("/issues/1").text)
            self.assertIn("Already imported", client.post("/import", files=data).text)
            self.assertIn("one.txt", client.post("/reset").text)
            cleared = client.post("/reset", data={"confirm": "yes"})
            self.assertIn("No weeks imported", cleared.text)
            self.assertEqual(self.load(record()), Summary(1, 1, 0, 0))
