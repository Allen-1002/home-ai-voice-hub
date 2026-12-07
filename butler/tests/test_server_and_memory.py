import json
from contextlib import asynccontextmanager

from fastapi.testclient import TestClient

from butler.config import Settings
from butler.memory import Memory
from butler.prompts import build_instructions
from butler.server import create_app


def test_memory_and_prompt():
    m = Memory(":memory:")
    fid = m.add_fact("喜欢暖光")
    cid = m.start_conversation()
    m.add_message(cid, "user", "你好")
    m.add_message(cid, "assistant", "")
    m.end_conversation(cid, "打了个招呼")
    assert m.transcript(cid) == [("user", "你好")]
    text = build_instructions("贾维斯", "先生", m.list_facts(), m.recent_summaries(), None)
    assert f"{fid}: 喜欢暖光" in text and "打了个招呼" in text and "没有连接 Home Assistant" in text


class Up:
    def __init__(self):
        self.sent = []

    async def send(self, msg):
        self.sent.append(json.loads(msg))

    def __aiter__(self):
        return self

    async def __anext__(self):
        import asyncio
        await asyncio.sleep(3600)


def test_server_websocket(tmp_path):
    up = Up()

    @asynccontextmanager
    async def factory():
        yield up

    settings = Settings(openai_api_key="k", data_dir=tmp_path, idle_timeout_s=0)
    app = create_app(settings, upstream_factory=factory)
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/static/app.js").status_code == 200
        h = client.get("/api/health").json()
        assert h["home_assistant"] == "not_configured" and h["openai_key"]
        with client.websocket_connect("/ws") as ws:
            assert ws.receive_json() == {"type": "status", "state": "listening"}
            ws.send_bytes(b"\x00\x00" * 10)
            ws.send_text(json.dumps({"type": "stop"}))
            while True:
                ev = ws.receive_json()
                if ev.get("state") == "stopped":
                    break
        assert any(e["type"] == "input_audio_buffer.append" for e in up.sent)
        assert client.get("/api/memory").json()["facts"] == []


def test_server_without_key(tmp_path):
    app = create_app(Settings(openai_api_key="", data_dir=tmp_path))
    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "error"
