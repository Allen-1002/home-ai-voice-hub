from fastapi import APIRouter
from app.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict:
    settings = get_settings()
    return {
        "ok": True,
        "service": "home-ai-voice-hub",
        "env": settings.APP_ENV,
    }
