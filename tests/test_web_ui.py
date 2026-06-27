import os

from fastapi.testclient import TestClient

os.environ.setdefault("HA_TOKEN", "")
os.environ.setdefault("OPENAI_API_KEY", "")

from app.main import app


client = TestClient(app)


def test_ui_returns_200():
    response = client.get("/ui")
    assert response.status_code == 200


def test_ui_returns_html():
    response = client.get("/ui")
    assert "text/html" in response.headers["content-type"]


def test_ui_contains_title():
    response = client.get("/ui")
    assert "Home AI Voice Hub" in response.text


def test_ui_does_not_expose_secrets():
    response = client.get("/ui")
    text = response.text
    assert "HA_TOKEN" not in text
    assert "OPENAI_API_KEY" not in text
    assert "sk-" not in text


def test_static_app_js_accessible():
    response = client.get("/static/app.js")
    assert response.status_code == 200
    assert "function" in response.text or "const " in response.text


def test_static_styles_css_accessible():
    response = client.get("/static/styles.css")
    assert response.status_code == 200
    assert "container" in response.text


def test_health_still_works():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_command_endpoint_still_works():
    response = client.post("/api/command", json={"text": "你好", "source": "web"})
    assert response.status_code == 200
    assert "ok" in response.json()


def test_root_endpoint_includes_ui():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["ui"] == "/ui"
