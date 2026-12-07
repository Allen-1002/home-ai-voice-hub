"""Record one sample per realtime voice, so the user can pick a voice.

    python -m butler voices        -> writes voice_samples/<voice>.wav
"""

from __future__ import annotations

import asyncio
import base64
import json
import wave
from pathlib import Path

from butler.config import BASE_DIR, load_settings

VOICES = ["marin", "cedar", "coral", "sage", "ash", "ballad", "verse", "alloy", "echo", "shimmer"]
SAMPLE_TEXT = "晚上好。书房的灯已经调暗了，空调二十六度。今天辛苦了，要不要放点音乐歇一会儿？"


async def record(voice: str, out_dir: Path) -> Path:
    from websockets.asyncio.client import connect

    settings = load_settings()
    audio = bytearray()
    async with connect(
        settings.realtime_url,
        additional_headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        max_size=None,
        open_timeout=15,
    ) as ws:
        await ws.send(json.dumps({
            "type": "session.update",
            "session": {
                "type": "realtime",
                "model": settings.realtime_model,
                "instructions": "你是一个朗读助手。用自然、放松的中文口语，一字不差地朗读用户给你的句子，不要添加任何内容。",
                "output_modalities": ["audio"],
                "audio": {
                    "input": {"turn_detection": None},
                    "output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": voice},
                },
            },
        }))
        await ws.send(json.dumps({
            "type": "conversation.item.create",
            "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": SAMPLE_TEXT}]},
        }))
        await ws.send(json.dumps({"type": "response.create"}))
        async for raw in ws:
            event = json.loads(raw)
            kind = event.get("type")
            if kind == "response.output_audio.delta":
                audio.extend(base64.b64decode(event["delta"]))
            elif kind == "error":
                raise RuntimeError(event.get("error", {}).get("message", "unknown error"))
            elif kind == "response.done":
                break
    path = out_dir / f"{voice}.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(bytes(audio))
    return path


async def record_all() -> Path:
    out_dir = BASE_DIR / "voice_samples"
    out_dir.mkdir(exist_ok=True)
    for voice in VOICES:
        try:
            path = await record(voice, out_dir)
            print(f"✓ {voice}  -> {path.name}")
        except Exception as exc:
            print(f"✗ {voice}: {exc}")
    return out_dir


def main() -> None:
    out_dir = asyncio.run(record_all())
    print(f"试听文件在：{out_dir}")
