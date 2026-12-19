from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import database
from .ingest import ingest

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE / "templates")


def create_app(path: Path = BASE.parent / "instance" / "reports.sqlite3") -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.initialize(path)
        yield

    app = FastAPI(title="Crash Report Categoriser", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request, repeat: int | None = None, empty: bool = False):
        context = database.dashboard(path)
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
