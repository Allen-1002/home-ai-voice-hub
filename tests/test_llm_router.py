import pytest

from app.llm.prompts import build_system_prompt
from app.llm.providers import (
    BaseChatProvider,
    FakeChatProvider,
    ProviderCapability,
    ProviderError,
    ProviderRegistry,
    ProviderResult,
)
from app.llm.router import LLMProvider, LLMRouter, LLMRouterResult, ToolCall
from app.llm.tools import BLOCKED_TOOL_NAMES, get_tool_definitions, is_allowed_tool, is_blocked_tool


class FixedProvider(LLMProvider):
    def __init__(self, response: dict):
        self._response = response
        super().__init__(provider_id="fixed", model="fixed-model")

    def generate(self, messages, tools):
        return ProviderResult(raw=self._response, reply=self._response.get("reply"), tool_calls=self._response.get("tool_calls", []))


def test_system_prompt_contains_safety_principles():
    prompt = build_system_prompt()
    assert "不能直接控制设备" in prompt
    assert "只能使用系统提供的工具" in prompt
    assert "不能编造工具执行结果" in prompt
    assert "高风险动作" in prompt


def test_tool_definitions_only_allow_allowed_tools():
    definitions = get_tool_definitions()
    names = {tool["function"]["name"] for tool in definitions}
    assert "turn_on_light" in names
    assert "turn_off_light" in names
    assert "get_home_status" in names
    assert "set_ac_temperature" in names
    assert "activate_scene" in names
    assert "call_any_homeassistant_service" not in names
    assert "unlock_door" not in names


def test_blocked_tools():
    assert "unlock_door" in BLOCKED_TOOL_NAMES
    assert "execute_shell" in BLOCKED_TOOL_NAMES
    assert is_blocked_tool("unlock_door") is True
    assert is_allowed_tool("unlock_door") is False


def test_turn_on_light_schema_no_entity_id():
    definitions = get_tool_definitions()
    tool = next(t for t in definitions if t["function"]["name"] == "turn_on_light")
    schema_str = str(tool)
    assert "entity_id" not in schema_str
    assert "homeassistant" not in schema_str


def test_open_study_light_returns_tool_call():
    router = LLMRouter()
    result = router.route("打开书房灯")
    assert result.ok is True
    assert result.type == "tool_call"
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "turn_on_light"
    assert result.tool_calls[0].arguments["room"] == "study"


def test_close_study_light_returns_tool_call():
    router = LLMRouter()
    result = router.route("关闭书房灯")
    assert result.ok is True
    assert result.type == "tool_call"
    assert result.tool_calls[0].name == "turn_off_light"


def test_home_status_returns_tool_call():
    router = LLMRouter()
    result = router.route("家里现在状态怎么样")
    assert result.ok is True
    assert result.type == "tool_call"
    assert result.tool_calls[0].name == "get_home_status"


def test_room_status_returns_tool_call():
    router = LLMRouter()
    result = router.route("书房状态怎么样")
    assert result.ok is True
    assert result.type == "tool_call"
    assert result.tool_calls[0].name == "get_room_status"


def test_unlock_door_returns_safe_reply():
    router = LLMRouter()
    result = router.route("打开门锁")
    assert result.ok is True
    assert result.type == "reply"
    assert "门锁" in result.reply
    assert "unlock_door" not in str(result.tool_calls)


def test_greeting_returns_reply():
    router = LLMRouter()
    result = router.route("你好")
    assert result.ok is True
    assert result.type == "reply"
    assert result.reply is not None


def test_unregistered_tool_rejected():
    router = LLMRouter(FixedProvider({"reply": None, "tool_calls": [{"name": "some_tool", "arguments": {}}]}))
    result = router.route("任意输入")
    assert result.ok is False
    assert result.type == "error"


def test_blocked_tool_in_provider_rejected():
    router = LLMRouter(FixedProvider({"reply": None, "tool_calls": [{"name": "unlock_door", "arguments": {"room": "entrance"}}]}))
    result = router.route("任意输入")
    assert result.ok is False
    assert result.type == "error"


def test_arguments_not_dict_rejected():
    router = LLMRouter(FixedProvider({"reply": None, "tool_calls": [{"name": "turn_on_light", "arguments": "study"}]}))
    result = router.route("任意输入")
    assert result.ok is False


def test_invalid_brightness_rejected():
    router = LLMRouter(FixedProvider({"reply": None, "tool_calls": [{"name": "set_light_brightness", "arguments": {"room": "study", "brightness": 0}}]}))
    result = router.route("任意输入")
    assert result.ok is False


def test_fake_completion_without_tool_call_rejected():
    router = LLMRouter(FixedProvider({"reply": "灯已经打开了", "tool_calls": []}))
    result = router.route("任意输入")
    assert result.ok is False
    assert result.type == "error"


def test_tool_call_with_fake_completion_rejected():
    router = LLMRouter(
        FixedProvider(
            {
                "reply": "灯已经打开了",
                "tool_calls": [{"name": "turn_on_light", "arguments": {"room": "study"}}],
            }
        )
    )
    result = router.route("任意输入")
    assert result.ok is False
    assert result.type == "error"


def test_default_registry_uses_fake_provider():
    router = LLMRouter()
    provider = router._registry.get_default()
    assert provider is not None
    assert provider.provider_id == "fake"


def test_openai_compatible_mock_provider_tool_call():
    from app.llm.providers import OpenAICompatibleChatProvider, ProviderResult

    class MockOpenAIProvider(OpenAICompatibleChatProvider):
        def generate(self, messages, tools):
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "turn_on_light", "arguments": {"room": "study", "light": "main"}}]},
                tool_calls=[{"name": "turn_on_light", "arguments": {"room": "study", "light": "main"}}],
            )

    registry = ProviderRegistry()
    registry.register(MockOpenAIProvider(provider_id="openai_compatible", api_key="test-key", client=None))
    registry.set_default("openai_compatible")
    router = LLMRouter(registry=registry)

    result = router.route("打开书房灯")
    assert result.ok is True
    assert result.type == "tool_call"
    assert result.tool_calls[0].name == "turn_on_light"


def test_openai_compatible_unregistered_tool_rejected():
    from app.llm.providers import OpenAICompatibleChatProvider, ProviderResult

    class MockOpenAIProvider(OpenAICompatibleChatProvider):
        def generate(self, messages, tools):
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "unknown_tool", "arguments": {}}]},
                tool_calls=[{"name": "unknown_tool", "arguments": {}}],
            )

    registry = ProviderRegistry()
    registry.register(MockOpenAIProvider(provider_id="openai_compatible", api_key="test-key", client=None))
    registry.set_default("openai_compatible")
    router = LLMRouter(registry=registry)

    result = router.route("任意输入")
    assert result.ok is False
    assert result.type == "error"


def test_openai_compatible_fake_completion_rejected():
    from app.llm.providers import OpenAICompatibleChatProvider, ProviderResult

    class MockOpenAIProvider(OpenAICompatibleChatProvider):
        def generate(self, messages, tools):
            return ProviderResult(
                raw={"reply": "灯已经打开了", "tool_calls": []},
                reply="灯已经打开了",
                tool_calls=[],
            )

    registry = ProviderRegistry()
    registry.register(MockOpenAIProvider(provider_id="openai_compatible", api_key="test-key", client=None))
    registry.set_default("openai_compatible")
    router = LLMRouter(registry=registry)

    result = router.route("任意输入")
    assert result.ok is False
    assert result.type == "error"


def test_registry_register_fake_provider():
    registry = ProviderRegistry()
    fake = FakeChatProvider(provider_id="test-fake")
    registry.register(fake)
    assert registry.get("test-fake") is fake


def test_registry_duplicate_provider_id_raises():
    registry = ProviderRegistry()
    registry.register(FakeChatProvider(provider_id="dup"))
    with pytest.raises(ProviderError):
        registry.register(FakeChatProvider(provider_id="dup"))


def test_registry_get_default_is_first_enabled():
    registry = ProviderRegistry()
    fake = FakeChatProvider(provider_id="first")
    registry.register(fake)
    assert registry.get_default() is fake


def test_registry_route_by_id():
    registry = ProviderRegistry()
    registry.register(FakeChatProvider(provider_id="alpha"))
    registry.register(FakeChatProvider(provider_id="beta"))
    assert registry.route("beta").provider_id == "beta"


def test_registry_route_missing_fallback_first_enabled():
    registry = ProviderRegistry()
    registry.register(FakeChatProvider(provider_id="alpha"))
    registry.register(FakeChatProvider(provider_id="beta"))
    assert registry.route("missing").provider_id == "alpha"


def test_registry_list_by_capability():
    registry = ProviderRegistry()
    registry.register(FakeChatProvider(provider_id="chatty"))
    providers = registry.list_by_capability(ProviderCapability.CHAT)
    assert len(providers) == 1
    assert providers[0].provider_id == "chatty"


def test_registry_disabled_not_fallback():
    registry = ProviderRegistry()
    disabled = FakeChatProvider(provider_id="disabled")
    disabled.enabled = False
    enabled = FakeChatProvider(provider_id="enabled")
    registry.register(disabled)
    registry.register(enabled)
    assert registry.get_first_enabled() is enabled


def test_router_default_registry_handles_study_light():
    router = LLMRouter()
    result = router.route("打开书房灯")
    assert result.ok is True
    assert result.type == "tool_call"
    assert result.tool_calls[0].name == "turn_on_light"


def test_router_specified_provider_id():
    registry = ProviderRegistry()
    registry.register(FakeChatProvider(provider_id="fake"))
    router = LLMRouter(registry=registry, default_provider_id="fake")
    result = router.route("打开书房灯", provider_id="fake")
    assert result.ok is True
    assert result.tool_calls[0].name == "turn_on_light"


def test_router_no_enabled_provider_returns_error():
    registry = ProviderRegistry()
    disabled = FakeChatProvider(provider_id="disabled")
    disabled.enabled = False
    registry.register(disabled)
    router = LLMRouter(registry=registry)
    result = router.route("你好")
    assert result.ok is False
    assert result.type == "error"
    assert "No enabled chat provider" in result.error
