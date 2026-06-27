from fastapi import FastAPI

from app.api import command, health, web


def create_app() -> FastAPI:
    app = FastAPI(title="Home AI Voice Hub")

    app.include_router(health.router)
    app.include_router(command.router)
    app.include_router(web.router)
    web.mount_static_files(app)

    @app.get("/")
    def root() -> dict:
        return {
            "service": "home-ai-voice-hub",
            "status": "running",
            "docs": "/docs",
            "ui": "/ui",
        }

    return app


app = create_app()
