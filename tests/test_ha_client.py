import json
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.ha.client import (
    HomeAssistantAuthError,
    HomeAssistantClient,
    HomeAssistantError,
    HomeAssistantNotFoundError,
    HomeAssistantTimeoutError,
)


def make_settings(token: str = "test-token") -> Settings:
    return Settings(
        HA_BASE_URL="http://ha.test",
        HA_TOKEN=token,
        HA_TIMEOUT=5,
    )


def make_mock_transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def test_get_state_success():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-token"
        assert str(request.url).endswith("/api/states/light.study_main")
        return httpx.Response(200, json={"entity_id": "light.study_main", "state": "on"})

    client = HomeAssistantClient(
        settings=make_settings(),
        client=httpx.Client(transport=make_mock_transport(handler)),
    )
    result = client.get_state("light.study_main")
    assert result["state"] == "on"


def test_call_service_success():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-token"
        assert str(request.url).endswith("/api/services/light/turn_on")
        body = json.loads(request.content)
        assert body["entity_id"] == "light.study_main"
        return httpx.Response(200, json={"message": "success"})

    client = HomeAssistantClient(
        settings=make_settings(),
        client=httpx.Client(transport=make_mock_transport(handler)),
    )
    result = client.call_service("light", "turn_on", {"entity_id": "light.study_main"})
    assert result["message"] == "success"


def test_auth_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="Unauthorized")

    client = HomeAssistantClient(
        settings=make_settings(),
        client=httpx.Client(transport=make_mock_transport(handler)),
    )
    with pytest.raises(HomeAssistantAuthError):
        client.get_state("light.study_main")


def test_not_found_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="Not Found")

    client = HomeAssistantClient(
        settings=make_settings(),
        client=httpx.Client(transport=make_mock_transport(handler)),
    )
    with pytest.raises(HomeAssistantNotFoundError):
        client.get_state("light.missing")


def test_timeout_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out")

    client = HomeAssistantClient(
        settings=make_settings(),
        client=httpx.Client(transport=make_mock_transport(handler)),
    )
    with pytest.raises(HomeAssistantTimeoutError):
        client.get_state("light.study_main")


def test_missing_token():
    client = HomeAssistantClient(settings=Settings(HA_BASE_URL="http://ha.test"))
    with pytest.raises(HomeAssistantError) as exc_info:
        client.get_state("light.study_main")
    assert "HA_TOKEN" in str(exc_info.value)
    assert "test-token" not in str(exc_info.value)


def test_error_message_does_not_leak_token():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection failed")

    client = HomeAssistantClient(
        settings=make_settings(token="secret-token-123"),
        client=httpx.Client(transport=make_mock_transport(handler)),
    )
    with pytest.raises(HomeAssistantError) as exc_info:
        client.get_state("light.study_main")
    assert "secret-token-123" not in str(exc_info.value)
