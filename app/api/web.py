from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


router = APIRouter(tags=["web"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = BASE_DIR / "static"


@router.get("/ui")
def web_panel() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


def mount_static_files(app) -> None:
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
