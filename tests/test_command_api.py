import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("HA_TOKEN", "")
os.environ.setdefault("OPENAI_API_KEY", "")

from app.main import app


client = TestClient(app)


def test_command_endpoint_exists():
    response = client.post("/api/command", json={"text": "你好"})
    assert response.status_code == 200
    data = response.json()
    assert "ok" in data
    assert "request_id" in data
    assert "reply" in data
    assert "actions" in data
    assert "need_confirm" in data


def test_empty_text_returns_error():
    response = client.post("/api/command", json={"text": ""})
    assert response.status_code == 422


def test_command_response_fields():
    response = client.post("/api/command", json={"text": "你好", "source": "web", "satellite_id": "test_phone", "room": "study"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["request_id"].startswith("req_")
    assert isinstance(data["reply"], str)
    assert data["actions"] == []
    assert data["need_confirm"] is False
    assert "error" in data


def test_command_does_not_expose_secrets():
    response = client.post("/api/command", json={"text": "你好"})
    text = response.text
    assert "HA_TOKEN" not in text
    assert "OPENAI_API_KEY" not in text
    assert "Authorization" not in text
