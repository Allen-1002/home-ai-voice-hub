from fastapi import FastAPI

from app.api import health


def create_app() -> FastAPI:
    app = FastAPI(title="Home AI Voice Hub")

    app.include_router(health.router)

    @app.get("/")
    def root() -> dict:
        return {
            "service": "home-ai-voice-hub",
            "status": "running",
            "docs": "/docs",
        }

    return app


app = create_app()
