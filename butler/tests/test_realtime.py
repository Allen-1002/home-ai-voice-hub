import asyncio
import base64
import json
from contextlib import asynccontextmanager

import pytest

from butler.config import Settings
from butler.realtime import ButlerSession
from butler.tools import Toolbox


class FakeUpstream:
    """Plays scripted server events; records what the gateway sends."""

    def __init__(self, script):
        self.sent = []
        self.inbox = asyncio.Queue()
        self.script = script

    async def send(self, message):
        ev = json.loads(message)
        self.sent.append(ev)
        for trigger, replies in self.script:
            if trigger(ev):
                for r in replies:
                    await self.inbox.put(r)

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self.inbox.get()
        if item is None:
            raise StopAsyncIteration
        return json.dumps(item)


class FakeClient:
    def __init__(self):
        self.audio = []
        self.events = []
        self.closed = False

    async def send_audio(self, pcm):
        self.audio.append(pcm)

    async def send_event(self, event):
        self.events.append(event)

    async def close(self):
        self.closed = True


def factory(up):
    @asynccontextmanager
    async def cm():
        yield up
    return cm


def settings():
    return Settings(openai_api_key="k", idle_timeout_s=0)


async def run_until(session, cond, timeout=3):
    task = asyncio.create_task(session.run())
    for _ in range(int(timeout / 0.02)):
        await asyncio.sleep(0.02)
        if cond():
            break
    session.stop()
    await asyncio.wait_for(task, 3)


async def test_session_update_and_tool_roundtrip(ha, fake_ha, policy, memory):
    call = {"type": "function_call", "name": "control_device", "call_id": "c1",
            "arguments": json.dumps({"entity_id": "light.study_main", "action": "turn_on"})}
    script = [
        (lambda e: e["type"] == "session.update", [
            {"type": "input_audio_buffer.speech_started"},
            {"type": "conversation.item.input_audio_transcription.completed", "transcript": "开灯"},
            {"type": "response.created"},
            {"type": "response.done", "response": {"status": "completed", "output": [call]}},
        ]),
        (lambda e: e["type"] == "conversation.item.create" and e["item"]["type"] == "function_call_output", [
            {"type": "response.output_audio.delta", "item_id": "a1", "delta": base64.b64encode(b"\x00\x01" * 2400).decode()},
            {"type": "response.output_audio_transcript.done", "transcript": "书房灯已打开。"},
            {"type": "response.done", "response": {"status": "completed", "output": []}},
        ]),
    ]
    up = FakeUpstream(script)
    client = FakeClient()
    s = ButlerSession(settings(), Toolbox(ha, policy, memory), memory, ha, client, upstream_factory=factory(up), greet=False)
    await run_until(s, lambda: any(e.get("text") == "书房灯已打开。" for e in client.events))

    update = up.sent[0]["session"]
    assert update["type"] == "realtime"
    assert update["audio"]["input"]["format"] == {"type": "audio/pcm", "rate": 24000}
    assert "书房主灯" in update["instructions"]
    assert {t["name"] for t in update["tools"]} >= {"control_device", "remember"}

    assert fake_ha.calls[0][:2] == ("light", "turn_on")
    out = [e for e in up.sent if e["type"] == "conversation.item.create"][0]["item"]
    assert out["call_id"] == "c1" and json.loads(out["output"])["ok"] is True
    assert up.sent[-1]["type"] == "response.create"
    assert sum(len(a) for a in client.audio) == 4800
    assert {"type": "audio_start", "item_id": "a1"} in client.events
    assert memory.transcript(s.conversation_id) == [("user", "开灯"), ("assistant", "书房灯已打开。")]
    assert client.closed


async def test_interrupt_truncates(ha, policy, memory):
    one_second = base64.b64encode(b"\x00\x00" * 24000).decode()
    script = [(lambda e: e["type"] == "session.update", [
        {"type": "response.output_audio.delta", "item_id": "a1", "delta": one_second},
        {"type": "input_audio_buffer.speech_started"},
    ])]
    up = FakeUpstream(script)
    client = FakeClient()
    s = ButlerSession(settings(), Toolbox(ha, policy, memory), memory, ha, client, upstream_factory=factory(up), greet=False)

    async def interrupt_reply():
        while not any(e["type"] == "interrupt" for e in client.events):
            await asyncio.sleep(0.01)
        await s.on_client_event({"type": "playback_stopped", "item_id": "a1", "played_ms": 300})

    helper = asyncio.create_task(interrupt_reply())
    await run_until(s, lambda: any(e["type"] == "conversation.item.truncate" for e in up.sent))
    await helper
    trunc = [e for e in up.sent if e["type"] == "conversation.item.truncate"][0]
    assert trunc == {"type": "conversation.item.truncate", "item_id": "a1", "content_index": 0, "audio_end_ms": 300}


async def test_text_input_and_audio_forwarding(ha, policy, memory):
    up = FakeUpstream([])
    client = FakeClient()
    s = ButlerSession(settings(), Toolbox(ha, policy, memory), memory, ha, client, upstream_factory=factory(up), greet=True)
    task = asyncio.create_task(s.run())
    await asyncio.sleep(0.1)
    await s.on_client_audio(b"\x01\x02")
    await s.on_client_event({"type": "text", "text": "你好"})
    await asyncio.sleep(0.05)
    s.stop()
    await asyncio.wait_for(task, 3)
    types = [e["type"] for e in up.sent]
    assert types[:2] == ["session.update", "response.create"]  # greeting
    assert "input_audio_buffer.append" in types
    msg = [e for e in up.sent if e["type"] == "conversation.item.create"][0]
    assert msg["item"]["content"][0] == {"type": "input_text", "text": "你好"}


async def test_reconnect_carries_transcript(ha, policy, memory):
    ups = []

    @asynccontextmanager
    async def cm():
        up = FakeUpstream([])
        ups.append(up)
        if len(ups) == 1:
            await up.inbox.put({"type": "conversation.item.input_audio_transcription.completed", "transcript": "记得我刚才说的"})
            await up.inbox.put(None)  # upstream closes (e.g. 60 min limit)
        yield up

    client = FakeClient()
    s = ButlerSession(settings(), Toolbox(ha, policy, memory), memory, ha, client, upstream_factory=cm, greet=False)
    await run_until(s, lambda: len(ups) >= 2 and ups[1].sent)
    assert "记得我刚才说的" in ups[1].sent[0]["session"]["instructions"]
    assert any(e.get("state") == "reconnecting" for e in client.events)


async def test_connection_failure_gives_up(ha, policy, memory, monkeypatch):
    @asynccontextmanager
    async def broken():
        raise OSError("no route")
        yield

    async def no_sleep(_):
        return None

    monkeypatch.setattr("butler.realtime.asyncio.sleep", no_sleep)
    client = FakeClient()
    s = ButlerSession(settings(), Toolbox(ha, policy, memory), memory, ha, client, upstream_factory=broken)
    await asyncio.wait_for(s.run(), 3)
    assert sum(e["type"] == "error" for e in client.events) == 3
    assert client.closed
