from dataclasses import dataclass, field
from typing import Any, Optional

from app.config import get_settings
from app.core.errors import AppError
from app.llm.prompts import build_system_prompt
from app.llm.providers import (
    BaseChatProvider,
    ProviderRegistry,
    ProviderResult,
    create_default_registry,
)
from app.llm.tools import (
    BLOCKED_TOOL_NAMES,
    ToolValidationError,
    get_tool_definitions,
    is_allowed_tool,
    is_blocked_tool,
    validate_tool_arguments,
)


class LLMError(AppError):
    """Raised when LLM routing fails."""


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMRouterResult:
    ok: bool
    type: str
    reply: Optional[str]
    tool_calls: list[ToolCall] = field(default_factory=list)
    error: Optional[str] = None


class LLMProvider(BaseChatProvider):
    """Backwards-compatible alias for BaseChatProvider."""

    def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ProviderResult:
        raise NotImplementedError("Subclasses must implement generate()")


class FakeLLMProvider(LLMProvider, BaseChatProvider):
    """Backwards-compatible alias that delegates to FakeChatProvider."""

    def __init__(self, provider_id: str = "fake", model: str = "fake-chat"):
        from app.llm.providers import FakeChatProvider

        self._provider = FakeChatProvider(provider_id=provider_id, model=model)

    def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ProviderResult:
        return self._provider.generate(messages, tools)


class LLMRouter:
    def __init__(
        self,
        provider: Optional[BaseChatProvider] = None,
        registry: Optional[ProviderRegistry] = None,
        default_provider_id: Optional[str] = None,
    ):
        if provider is not None:
            self._registry = ProviderRegistry()
            self._registry.register(provider)
            self._registry.set_default(provider.provider_id)
        else:
            self._registry = registry or create_default_registry()
            if default_provider_id is not None:
                if self._registry.get(default_provider_id) is not None:
                    self._registry.set_default(default_provider_id)
            elif registry is None:
                settings = get_settings()
                target = settings.LLM_DEFAULT_PROVIDER_ID or "fake"
                if self._registry.get(target) is not None:
                    self._registry.set_default(target)

    def route(
        self,
        text: str,
        context: Optional[dict[str, Any]] = None,
        provider_id: Optional[str] = None,
    ) -> LLMRouterResult:
        context = context or {}
        system_prompt = build_system_prompt(
            room_context=context.get("room"),
            device_summary=context.get("device_summary"),
        )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ]

        provider = self._registry.route(provider_id)
        if provider is None:
            return LLMRouterResult(ok=False, type="error", reply=None, error="No enabled chat provider available")

        try:
            result = provider.generate(messages, get_tool_definitions())
        except Exception as exc:
            return LLMRouterResult(ok=False, type="error", reply=None, error=f"Provider error: {exc}")

        return self._parse_provider_output(result)

    def _parse_provider_output(self, result: ProviderResult) -> LLMRouterResult:
        raw = result.raw
        if not isinstance(raw, dict):
            return LLMRouterResult(ok=False, type="error", reply=None, error="Provider output is not a dict")

        reply = raw.get("reply")
        raw_tool_calls = raw.get("tool_calls")

        if raw_tool_calls is not None:
            if not isinstance(raw_tool_calls, list):
                return LLMRouterResult(ok=False, type="error", reply=reply, error="tool_calls must be a list")

            if raw_tool_calls:
                tool_calls = self._parse_tool_calls(raw_tool_calls)
                if tool_calls is None:
                    return LLMRouterResult(ok=False, type="error", reply=reply, error="Invalid tool call format")

                if reply is not None and self._looks_like_fake_completion(reply):
                    return LLMRouterResult(
                        ok=False,
                        type="error",
                        reply=None,
                        error="Model claimed completion without tool call; response rejected as unreliable",
                    )

                return LLMRouterResult(ok=True, type="tool_call", reply=reply, tool_calls=tool_calls)

        if reply is None:
            return LLMRouterResult(ok=False, type="error", reply=None, error="Provider returned neither reply nor tool_calls")

        if self._looks_like_fake_completion(reply):
            return LLMRouterResult(
                ok=False,
                type="error",
                reply=None,
                error="Model claimed completion without tool call; response rejected as unreliable",
            )

        return LLMRouterResult(ok=True, type="reply", reply=reply, tool_calls=[])

    def _parse_tool_calls(self, raw_tool_calls: list[Any]) -> Optional[list[ToolCall]]:
        tool_calls: list[ToolCall] = []
        for item in raw_tool_calls:
            if not isinstance(item, dict):
                return None
            name = item.get("name")
            arguments = item.get("arguments")

            if not isinstance(name, str) or not isinstance(arguments, dict):
                return None

            if is_blocked_tool(name):
                return None

            if not is_allowed_tool(name):
                return None

            try:
                validate_tool_arguments(name, arguments)
            except ToolValidationError:
                return None

            tool_calls.append(ToolCall(name=name, arguments=arguments))

        return tool_calls

    @staticmethod
    def _looks_like_fake_completion(reply: str) -> bool:
        indicators = ["已经打开", "已经关闭", "已完成", "已经调好"]
        return any(indicator in reply for indicator in indicators)
