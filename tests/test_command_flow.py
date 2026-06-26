import os
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("HA_TOKEN", "")
os.environ.setdefault("OPENAI_API_KEY", "")

from app.api.command import (
    CommandService,
    get_command_service,
    get_ha_client,
    get_llm_router,
    get_tool_executor,
)
from app.core.executor import ToolExecutor
from app.core.policy import PolicyEngine
from app.ha.client import HomeAssistantClient
from app.ha.mapper import DeviceMapper
from app.ha.state_checker import StateChecker
from app.llm.providers import FakeChatProvider, ProviderRegistry
from app.llm.router import LLMRouter
from app.main import app


@pytest.fixture
def mock_ha_client():
    client = MagicMock(spec=HomeAssistantClient)

    def get_state_side_effect(entity_id: str):
        return {"entity_id": entity_id, "state": "on"}

    client.get_state.side_effect = get_state_side_effect
    client.call_service.return_value = {}
    return client


def make_test_client(mock_ha_client: HomeAssistantClient):
    def override_ha_client():
        return mock_ha_client

    def override_tool_executor():
        return ToolExecutor(
            policy_engine=PolicyEngine(),
            mapper=DeviceMapper(),
            ha_client=mock_ha_client,
            state_checker=StateChecker(mock_ha_client),
        )

    app.dependency_overrides[get_ha_client] = override_ha_client
    app.dependency_overrides[get_tool_executor] = override_tool_executor
    return TestClient(app)


def test_turn_on_study_light_success(mock_ha_client):
    test_client = make_test_client(mock_ha_client)
    response = test_client.post("/api/command", json={"text": "打开书房灯", "source": "web", "room": "study"})

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert len(data["actions"]) == 1
    assert data["actions"][0]["tool"] == "turn_on_light"
    assert data["actions"][0]["status"] == "confirmed"
    assert data["need_confirm"] is False
    mock_ha_client.call_service.assert_called_once()


def test_unlock_door_safe_reply(mock_ha_client):
    test_client = make_test_client(mock_ha_client)
    response = test_client.post("/api/command", json={"text": "打开门锁", "source": "web"})

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert "门锁" in data["reply"]
    assert data["actions"] == []
    assert data["need_confirm"] is False
    mock_ha_client.call_service.assert_not_called()


def test_plain_reply_no_executor(mock_ha_client):
    test_client = make_test_client(mock_ha_client)
    response = test_client.post("/api/command", json={"text": "你好"})

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["actions"] == []
    assert data["reply"] is not None
    mock_ha_client.call_service.assert_not_called()


def test_unknown_tool_not_executed(mock_ha_client):
    from app.llm.providers import ProviderResult

    registry = ProviderRegistry()
    registry.register(
        FakeChatProvider(provider_id="fake-unknown"),
    )

    class UnknownToolProvider(FakeChatProvider):
        def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]):
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "unknown_tool", "arguments": {}}]},
                reply=None,
                tool_calls=[{"name": "unknown_tool", "arguments": {}}],
            )

    registry.register(UnknownToolProvider(provider_id="unknown"))
    registry.set_default("unknown")

    def override_llm_router():
        return LLMRouter(registry=registry)

    app.dependency_overrides[get_llm_router] = override_llm_router
    try:
        test_client = make_test_client(mock_ha_client)

        response = test_client.post("/api/command", json={"text": "执行未知操作", "source": "web"})

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False
        assert "无法理解" in data["reply"] or "无法处理" in data["reply"]
        mock_ha_client.call_service.assert_not_called()
    finally:
        del app.dependency_overrides[get_llm_router]


def test_executor_exception_handled():
    class ExplodingExecutor:
        def execute(self, tool_name: str, arguments: dict[str, Any], context: dict[str, Any]):
            raise RuntimeError("boom")

    def override_tool_executor():
        return ExplodingExecutor()

    app.dependency_overrides[get_tool_executor] = override_tool_executor
    test_client = TestClient(app)

    try:
        response = test_client.post("/api/command", json={"text": "打开书房灯", "source": "web"})

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False
        assert "error" in data
        assert any(a["status"] == "error" and "boom" in (a.get("message") or "") for a in data["actions"])
    finally:
        del app.dependency_overrides[get_tool_executor]


def test_command_service_process_reply():
    llm_router = LLMRouter()
    executor = MagicMock()
    service = CommandService(llm_router, executor)

    from app.api.command import CommandRequest

    request = CommandRequest(text="你好", source="web")
    response = service.process(request)

    assert response.ok is True
    assert response.actions == []
    assert response.reply is not None
    executor.execute.assert_not_called()
