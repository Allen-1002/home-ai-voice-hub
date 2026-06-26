import json
from dataclasses import dataclass, field
from typing import Any, Optional

from app.core.errors import AppError
from app.llm.prompts import build_system_prompt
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


class LLMProvider:
    def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        raise NotImplementedError("Subclasses must implement generate()")


class FakeLLMProvider(LLMProvider):
    """A deterministic fake provider for testing without network calls."""

    def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        text = ""
        for message in messages:
            if message.get("role") == "user":
                text += " " + str(message.get("content", ""))
        text = text.strip()

        if "打开门锁" in text or "开锁" in text:
            return {"reply": "门锁属于高风险操作，我不能直接执行。", "tool_calls": []}

        if "打开书房灯" in text:
            return {"reply": None, "tool_calls": [{"name": "turn_on_light", "arguments": {"room": "study", "light": "main"}}]}

        if "关闭书房灯" in text:
            return {"reply": None, "tool_calls": [{"name": "turn_off_light", "arguments": {"room": "study", "light": "main"}}]}

        if "家里状态" in text or "家里现在状态怎么样" in text:
            return {"reply": None, "tool_calls": [{"name": "get_home_status", "arguments": {}}]}

        if "书房状态" in text:
            return {"reply": None, "tool_calls": [{"name": "get_room_status", "arguments": {"room": "study"}}]}

        if "亮度" in text:
            return {
                "reply": None,
                "tool_calls": [{"name": "set_light_brightness", "arguments": {"room": "study", "light": "main", "brightness": 128}}],
            }

        if "空调 26" in text or "空调调到26" in text:
            return {
                "reply": None,
                "tool_calls": [{"name": "set_ac_temperature", "arguments": {"room": "bedroom", "climate": "ac", "temperature": 26}}],
            }

        if "写代码模式" in text:
            return {"reply": None, "tool_calls": [{"name": "activate_scene", "arguments": {"scene": "coding_mode"}}]}

        return {"reply": "你好，我在。请问有什么可以帮你？", "tool_calls": []}


class LLMRouter:
    def __init__(self, provider: Optional[LLMProvider] = None):
        self._provider = provider or FakeLLMProvider()

    def route(self, text: str, context: Optional[dict[str, Any]] = None) -> LLMRouterResult:
        context = context or {}
        system_prompt = build_system_prompt(
            room_context=context.get("room"),
            device_summary=context.get("device_summary"),
        )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ]

        try:
            raw = self._provider.generate(messages, get_tool_definitions())
        except Exception as exc:
            return LLMRouterResult(ok=False, type="error", reply=None, error=f"Provider error: {exc}")

        return self._parse_provider_output(raw)

    def _parse_provider_output(self, raw: Any) -> LLMRouterResult:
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
