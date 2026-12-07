"""FastAPI gateway: serves the web client and the /ws voice endpoint."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.websockets import WebSocketState

from butler.config import Settings, load_settings
from butler.ha import HAError, HomeAssistant
from butler.memory import Memory
from butler.policy import Policy
from butler.realtime import ButlerSession
from butler.tools import Toolbox

log = logging.getLogger("butler.server")
WEB_DIR = Path(__file__).resolve().parent / "web"


class WebSocketClient:
    def __init__(self, ws: WebSocket):
        self.ws = ws
        self._lock = asyncio.Lock()

    def _open(self) -> bool:
        return self.ws.client_state == WebSocketState.CONNECTED and self.ws.application_state == WebSocketState.CONNECTED

    async def send_audio(self, pcm: bytes) -> None:
        if self._open():
            async with self._lock:
                await self.ws.send_bytes(pcm)

    async def send_event(self, event: dict[str, Any]) -> None:
        if self._open():
            async with self._lock:
                await self.ws.send_text(json.dumps(event, ensure_ascii=False))

    async def close(self) -> None:
        if self._open():
            try:
                await self.ws.close()
            except RuntimeError:
                pass


def create_app(settings: Settings | None = None, upstream_factory=None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.memory = Memory(settings.data_dir / "butler.db")
        app.state.policy = Policy(settings.policy_config)
        app.state.ha = None
        if settings.ha_url and settings.ha_token:
            app.state.ha = HomeAssistant(
                settings.ha_url, settings.ha_token, settings.ha_config, is_visible=app.state.policy.is_visible
            )
        else:
            log.warning("HA_URL / HA_TOKEN not set: running without Home Assistant")
        app.state.toolbox = Toolbox(app.state.ha, app.state.policy, app.state.memory)
        yield
        if app.state.ha is not None:
            await app.state.ha.close()

    app = FastAPI(title="Butler gateway", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.get("/")
    async def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/api/health")
    async def health():
        ha_status = "not_configured"
        if app.state.ha is not None:
            try:
                await app.state.ha.ping()
                ha_status = "ok"
            except HAError as exc:
                ha_status = str(exc)
        return JSONResponse({
            "ok": True,
            "openai_key": bool(settings.openai_api_key),
            "model": settings.realtime_model,
            "home_assistant": ha_status,
        })

    @app.get("/api/memory")
    async def memory_view():
        mem: Memory = app.state.memory
        return {
            "facts": [{"id": i, "text": t} for i, t in mem.list_facts()],
            "recent_summaries": [{"started": ts, "summary": s} for ts, s in mem.recent_summaries(10)],
        }

    @app.websocket("/ws")
    async def voice(ws: WebSocket):
        await ws.accept()
        client = WebSocketClient(ws)
        if not settings.openai_api_key:
            await client.send_event({"type": "error", "message": "没有配置 OPENAI_API_KEY"})
            await client.close()
            return
        session = ButlerSession(
            settings,
            app.state.toolbox,
            app.state.memory,
            app.state.ha,
            client,
            upstream_factory=upstream_factory,
        )
        run_task = asyncio.create_task(session.run())
        try:
            while not run_task.done():
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes") is not None:
                    await session.on_client_audio(msg["bytes"])
                elif msg.get("text") is not None:
                    try:
                        await session.on_client_event(json.loads(msg["text"]))
                    except ValueError:
                        pass
        except Exception as exc:
            log.debug("client loop ended: %r", exc)
        finally:
            session.stop()
            await run_task

    return app
