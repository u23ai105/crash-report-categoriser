from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import database, issues
from .ingest import ingest

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE / "templates")


def utc(value: str) -> str:
    return value.removesuffix("+00:00").removesuffix(".000000").replace("T", " ")


templates.env.filters["utc"] = utc


def create_app(path: Path = BASE.parent / "instance" / "reports.sqlite3") -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.initialize(path)
        # Backfill any unassigned rows from the import-only prototype.
        with database.connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM reports LEFT JOIN assignments USING(report_id) "
                          "WHERE signature_id IS NULL LIMIT 1").fetchone():
                issues.assign_unmatched(db)
        yield

    app = FastAPI(title="Crash Report Categoriser", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request, status: str = "", repeat: int | None = None, empty: bool = False):
        context = database.dashboard(path)
        counts = Counter(row["status"] for row in context["issues"])
        context.update(counts=counts, selected=status if status in counts else "")
        if empty:
            context["message"] = "No report headers found. Select a weekly report file."
        if repeat is not None:
            item = next((row for row in context["history"] if row["week"] == repeat), None)
            if item:
                duplicates = item["added"] + item["duplicates"]
                context["message"] = (
                    f"Already imported in week {repeat}. No new week created. "
                    f"0 added · {duplicates:,} duplicates · {item['invalid']:,} invalid."
                )
        return templates.TemplateResponse(request=request, name="dashboard.html", context=context)

    @app.get("/issues/{issue_id}", response_class=HTMLResponse)
    def detail(request: Request, issue_id: int, page: int = Query(1, ge=1)):
        size = 25
        with database.connect(path) as db:
            db.execute("BEGIN")
            item = next((i for i in issues.summaries(db) if i["id"] == issue_id), None)
            if item is None or (page - 1) * size >= item["reports"]:
                raise HTTPException(404, "Issue or page not found")
            records = issues.reports_for(db, issue_id, page, size)
            week = db.execute("SELECT MAX(week) FROM imports").fetchone()[0]
        return templates.TemplateResponse(request=request, name="issue.html", context={
            "issue": item, "reports": records, "page": page, "week": week,
            "pages": (item["reports"] + size - 1) // size,
        })

    @app.post("/import")
    def upload(file: UploadFile):
        result = ingest(path, file.filename or "reports.txt", file.file)
        location = "/"
        if result.repeated:
            location = f"/?repeat={result.week}"
        elif result.week is None:
            location = "/?empty=true"
        return RedirectResponse(location, status_code=303)

    @app.post("/reset")
    def reset(confirm: str = Form("")):
        if confirm == "yes":
            database.reset(path)
        return RedirectResponse("/", status_code=303)

    return app


app = create_app()
