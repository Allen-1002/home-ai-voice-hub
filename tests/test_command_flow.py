import os

from fastapi.testclient import TestClient

os.environ.setdefault("HA_TOKEN", "")
os.environ.setdefault("OPENAI_API_KEY", "")

from app.main import app


client = TestClient(app)


def test_health_returns_200():
    response = client.get("/health")
    assert response.status_code == 200


def test_health_payload():
    response = client.get("/health")
    data = response.json()
    assert data["ok"] is True
    assert data["service"] == "home-ai-voice-hub"
    assert data["env"] == "development"


def test_health_does_not_expose_secrets():
    response = client.get("/health")
    text = response.text
    assert "HA_TOKEN" not in text
    assert "OPENAI_API_KEY" not in text
    assert "your_home_assistant_long_lived_token" not in text
    assert "your_openai_api_key" not in text
