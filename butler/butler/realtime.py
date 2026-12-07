"""One voice conversation: bridges a client (browser now, ESP32 later) to the OpenAI Realtime API.

Client -> gateway: binary frames of PCM16 mono 24 kHz audio, plus JSON control events.
Gateway -> client: binary frames of PCM16 mono 24 kHz audio, plus JSON events
(status, transcript, tool, audio_start, interrupt, idle, error).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Protocol

from butler.config import Settings
from butler.ha import HAError, HomeAssistant
from butler.memory import Memory
from butler.prompts import build_instructions
from butler.summarizer import summarize
from butler.tools import Toolbox

log = logging.getLogger("butler.realtime")

SAMPLE_RATE = 24000


class ClientLink(Protocol):
    async def send_audio(self, pcm: bytes) -> None: ...
    async def send_event(self, event: dict[str, Any]) -> None: ...
    async def close(self) -> None: ...


class Upstream(Protocol):
    async def send(self, message: str) -> None: ...
    def __aiter__(self) -> AsyncIterator[str]: ...


@asynccontextmanager
async def openai_upstream(settings: Settings):
    from websockets.asyncio.client import connect

    async with connect(
        settings.realtime_url,
        additional_headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        max_size=None,
        open_timeout=15,
    ) as ws:
        yield ws


class ButlerSession:
    MAX_RECONNECTS = 3

    def __init__(
        self,
        settings: Settings,
        toolbox: Toolbox,
        memory: Memory,
        ha: HomeAssistant | None,
        client: ClientLink,
        upstream_factory=None,
        greet: bool = True,
    ):
        self.settings = settings
        self.toolbox = toolbox
        self.memory = memory
        self.ha = ha
        self.client = client
        self._upstream_factory = upstream_factory or (lambda: openai_upstream(settings))
        self._greet = greet
        self._ws: Upstream | None = None
        self._stopped = asyncio.Event()
        self._connected_once = False
        self._last_activity = time.monotonic()
        self._audio_item: str | None = None
        self._audio_sent_ms = 0.0
        self._busy = False  # a response or tool call is in progress
        self.conversation_id: int | None = None

    # --- public API used by the server ------------------------------------------

    def stop(self) -> None:
        self._stopped.set()

    async def on_client_audio(self, pcm: bytes) -> None:
        if self._ws is None or not pcm:
            return
        await self._send({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm).decode()})

    async def on_client_event(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "text" and event.get("text", "").strip():
            text = event["text"].strip()
            self._touch()
            self._record("user", text)
            await self._send({
                "type": "conversation.item.create",
                "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]},
            })
            await self._send({"type": "response.create"})
        elif kind == "playback_stopped":
            await self._truncate(event.get("item_id"), float(event.get("played_ms", 0)))
        elif kind == "playback_done":
            pass  # informational; truncation state is reset by the next item or an interruption
        elif kind == "stop":
            self.stop()

    async def run(self) -> None:
        self.conversation_id = self.memory.start_conversation()
        failures = 0
        try:
            while not self._stopped.is_set():
                try:
                    await self._run_upstream()
                    failures = 0
                except Exception as exc:  # network / auth problems
                    failures += 1
                    log.warning("upstream failed (%s): %r", failures, exc)
                    await self._event({"type": "error", "message": f"连接语音模型失败：{exc.__class__.__name__}"})
                    if failures >= self.MAX_RECONNECTS:
                        break
                    await asyncio.sleep(failures)
        finally:
            self._ws = None
            await self._event({"type": "status", "state": "stopped"})
            await self.client.close()
            await self._finish_conversation()

    # --- upstream lifecycle -----------------------------------------------------

    async def _run_upstream(self) -> None:
        async with self._upstream_factory() as ws:
            self._ws = ws
            await self._send(await self._session_update())
            reconnect = self._connected_once
            self._connected_once = True
            self._touch()
            await self._event({"type": "status", "state": "listening"})
            if self._greet and not reconnect:
                await self._send({
                    "type": "response.create",
                    "response": {"instructions": "像朋友一样随口打个招呼，一句话，可以结合当前时间或你记得的事。"},
                })

            tasks = {
                asyncio.create_task(self._recv_loop(ws), name="recv"),
                asyncio.create_task(self._stopped.wait(), name="stop"),
                asyncio.create_task(self._idle_watch(), name="idle"),
            }
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            self._ws = None
            for task in done:
                if task.get_name() == "recv" and task.exception():
                    raise task.exception()
            if not self._stopped.is_set():
                await self._event({"type": "status", "state": "reconnecting"})

    async def _session_update(self) -> dict[str, Any]:
        device_list = None
        if self.ha is not None:
            try:
                device_list = self.ha.prompt_device_list(await self.ha.devices(refresh=True))
            except HAError as exc:
                log.warning("device discovery failed: %s", exc)
                await self._event({"type": "error", "message": f"读取 HA 设备失败：{exc}"})
        transcript = None
        if self._connected_once and self.conversation_id is not None:
            transcript = self.memory.transcript(self.conversation_id, limit=30)
        instructions = build_instructions(
            self.settings.butler_name,
            self.settings.user_title,
            self.memory.list_facts(),
            self.memory.recent_summaries(3),
            device_list,
            current_transcript=transcript,
        )
        return {
            "type": "session.update",
            "session": {
                "type": "realtime",
                "model": self.settings.realtime_model,
                "instructions": instructions,
                "output_modalities": ["audio"],
                "audio": {
                    "input": {
                        "format": {"type": "audio/pcm", "rate": SAMPLE_RATE},
                        "noise_reduction": {"type": "far_field"},
                        "transcription": {"model": self.settings.transcribe_model, "language": "zh"},
                        "turn_detection": {
                            "type": "semantic_vad",
                            "create_response": True,
                            "interrupt_response": True,
                        },
                    },
                    "output": {
                        "format": {"type": "audio/pcm", "rate": SAMPLE_RATE},
                        "voice": self.settings.realtime_voice,
                    },
                },
                "tools": self.toolbox.definitions,
                "tool_choice": "auto",
            },
        }

    async def _recv_loop(self, ws: Upstream) -> None:
        async for raw in ws:
            try:
                event = json.loads(raw)
            except (TypeError, ValueError):
                continue
            await self.handle_upstream_event(event)

    async def _idle_watch(self) -> None:
        timeout = self.settings.idle_timeout_s
        if timeout <= 0:
            await asyncio.Event().wait()
        while True:
            await asyncio.sleep(1)
            if not self._busy and self._audio_item is None and time.monotonic() - self._last_activity > timeout:
                await self._event({"type": "idle"})
                self.stop()
                return

    # --- upstream events --------------------------------------------------------

    async def handle_upstream_event(self, event: dict[str, Any]) -> None:
        kind = event.get("type", "")
        if kind == "response.output_audio.delta":
            item_id = event.get("item_id")
            if item_id != self._audio_item:
                self._audio_item = item_id
                self._audio_sent_ms = 0.0
                await self._event({"type": "audio_start", "item_id": item_id})
            pcm = base64.b64decode(event.get("delta", ""))
            self._audio_sent_ms += len(pcm) / 2 / SAMPLE_RATE * 1000
            self._touch()
            await self.client.send_audio(pcm)
        elif kind == "input_audio_buffer.speech_started":
            self._touch()
            if self._audio_item is not None:
                await self._event({"type": "interrupt", "item_id": self._audio_item})
            await self._event({"type": "status", "state": "user_speaking"})
        elif kind == "input_audio_buffer.speech_stopped":
            await self._event({"type": "status", "state": "thinking"})
        elif kind == "response.created":
            self._busy = True
        elif kind == "conversation.item.input_audio_transcription.completed":
            text = (event.get("transcript") or "").strip()
            if text:
                self._record("user", text)
                await self._event({"type": "transcript", "role": "user", "text": text})
        elif kind == "response.output_audio_transcript.done":
            text = (event.get("transcript") or "").strip()
            if text:
                self._record("assistant", text)
                await self._event({"type": "transcript", "role": "assistant", "text": text})
        elif kind == "response.done":
            self._touch()
            await self._on_response_done(event.get("response") or {})
        elif kind == "error":
            err = event.get("error") or {}
            log.warning("realtime error: %s", err)
            await self._event({"type": "error", "message": err.get("message", "未知错误")})

    async def _on_response_done(self, response: dict[str, Any]) -> None:
        calls = [o for o in response.get("output") or [] if o.get("type") == "function_call"]
        if not calls or response.get("status") == "cancelled":
            self._busy = False
            await self._event({"type": "status", "state": "listening"})
            return
        for call in calls:
            name = call.get("name", "")
            await self._event({"type": "tool", "name": name, "arguments": call.get("arguments", "{}")})
            result = await self.toolbox.execute(name, call.get("arguments") or "{}")
            await self._event({"type": "tool_result", "name": name, "result": result})
            await self._send({
                "type": "conversation.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call.get("call_id"),
                    "output": json.dumps(result, ensure_ascii=False),
                },
            })
        await self._send({"type": "response.create"})

    async def _truncate(self, item_id: str | None, played_ms: float) -> None:
        if not item_id or item_id != self._audio_item:
            return
        self._audio_item = None
        if played_ms >= self._audio_sent_ms - 50:
            return  # the whole answer was already heard; nothing to cut
        audio_end = int(max(0.0, played_ms))
        await self._send({
            "type": "conversation.item.truncate",
            "item_id": item_id,
            "content_index": 0,
            "audio_end_ms": audio_end,
        })

    # --- helpers ----------------------------------------------------------------

    def _touch(self) -> None:
        self._last_activity = time.monotonic()

    def _record(self, role: str, text: str) -> None:
        if self.conversation_id is not None:
            self.memory.add_message(self.conversation_id, role, text)

    async def _send(self, event: dict[str, Any]) -> None:
        ws = self._ws
        if ws is None:
            return
        try:
            await ws.send(json.dumps(event, ensure_ascii=False))
        except Exception as exc:
            log.debug("send failed: %r", exc)

    async def _event(self, event: dict[str, Any]) -> None:
        try:
            await self.client.send_event(event)
        except Exception as exc:
            log.debug("client send failed: %r", exc)

    async def _finish_conversation(self) -> None:
        if self.conversation_id is None:
            return
        transcript = self.memory.transcript(self.conversation_id)
        summary = await summarize(
            transcript,
            self.settings.openai_api_key,
            self.settings.openai_base_url,
            self.settings.text_model,
        )
        self.memory.end_conversation(self.conversation_id, summary)
        if summary:
            log.info("conversation %s summary: %s", self.conversation_id, summary)
