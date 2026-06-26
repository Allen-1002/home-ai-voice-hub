import json
from dataclasses import dataclass, field
from typing import Any, Optional

from app.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logger import get_logger


class ProviderCapability:
    CHAT = "chat"
    TOOL_CALLING = "tool_calling"


@dataclass
class ProviderConfig:
    provider_id: str
    provider_type: str
    model: str
    enabled: bool = True
    capabilities: set[str] = field(default_factory=lambda: {ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING})


@dataclass
class ProviderResult:
    raw: dict[str, Any]
    reply: Optional[str] = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


class ProviderError(AppError):
    """Raised when provider operations fail."""


class BaseChatProvider:
    def __init__(self, provider_id: str, model: str, capabilities: Optional[set[str]] = None, enabled: bool = True):
        self.provider_id = provider_id
        self.model = model
        self.capabilities = capabilities or {ProviderCapability.CHAT}
        self.enabled = enabled

    def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ProviderResult:
        raise NotImplementedError("Subclasses must implement generate()")

    def has_capability(self, capability: str) -> bool:
        return capability in self.capabilities


class FakeChatProvider(BaseChatProvider):
    """A deterministic fake provider for testing without network calls."""

    def __init__(self, provider_id: str = "fake", model: str = "fake-chat"):
        super().__init__(
            provider_id=provider_id,
            model=model,
            capabilities={ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING},
            enabled=True,
        )

    def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ProviderResult:
        text = ""
        for message in messages:
            if message.get("role") == "user":
                text += " " + str(message.get("content", ""))
        text = text.strip()

        if "打开门锁" in text or "开锁" in text:
            return ProviderResult(raw={"reply": "门锁属于高风险操作，我不能直接执行。", "tool_calls": []}, reply="门锁属于高风险操作，我不能直接执行。", tool_calls=[])

        if "打开书房灯" in text:
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "turn_on_light", "arguments": {"room": "study", "light": "main"}}]},
                tool_calls=[{"name": "turn_on_light", "arguments": {"room": "study", "light": "main"}}],
            )

        if "关闭书房灯" in text:
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "turn_off_light", "arguments": {"room": "study", "light": "main"}}]},
                tool_calls=[{"name": "turn_off_light", "arguments": {"room": "study", "light": "main"}}],
            )

        if "家里状态" in text or "家里现在状态怎么样" in text:
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "get_home_status", "arguments": {}}]},
                tool_calls=[{"name": "get_home_status", "arguments": {}}],
            )

        if "书房状态" in text:
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "get_room_status", "arguments": {"room": "study"}}]},
                tool_calls=[{"name": "get_room_status", "arguments": {"room": "study"}}],
            )

        if "亮度" in text:
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "set_light_brightness", "arguments": {"room": "study", "light": "main", "brightness": 128}}]},
                tool_calls=[{"name": "set_light_brightness", "arguments": {"room": "study", "light": "main", "brightness": 128}}],
            )

        if "空调 26" in text or "空调调到26" in text:
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "set_ac_temperature", "arguments": {"room": "bedroom", "climate": "ac", "temperature": 26}}]},
                tool_calls=[{"name": "set_ac_temperature", "arguments": {"room": "bedroom", "climate": "ac", "temperature": 26}}],
            )

        if "写代码模式" in text:
            return ProviderResult(
                raw={"reply": None, "tool_calls": [{"name": "activate_scene", "arguments": {"scene": "coding_mode"}}]},
                tool_calls=[{"name": "activate_scene", "arguments": {"scene": "coding_mode"}}],
            )

        return ProviderResult(
            raw={"reply": "你好，我在。请问有什么可以帮你？", "tool_calls": []},
            reply="你好，我在。请问有什么可以帮你？",
            tool_calls=[],
        )


class OpenAICompatibleChatProvider(BaseChatProvider):
    """OpenAI-compatible Chat Provider using the OpenAI SDK."""

    def __init__(
        self,
        provider_id: str = "openai_compatible",
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        settings: Optional[Settings] = None,
        client: Optional[Any] = None,
    ):
        super().__init__(
            provider_id=provider_id,
            model=model or "",
            capabilities={ProviderCapability.CHAT, ProviderCapability.TOOL_CALLING},
            enabled=True,
        )
        self._settings = settings or get_settings()
        self._model = model or self._settings.OPENAI_MODEL
        self._api_key = api_key or self._settings.OPENAI_API_KEY
        self._base_url = base_url or self._settings.OPENAI_BASE_URL
        self._timeout = timeout or self._settings.OPENAI_TIMEOUT
        self._client = client
        self._logger = get_logger(__name__)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import openai
        except ImportError as exc:
            raise ProviderError("openai package is not installed") from exc
        return openai.OpenAI(api_key=self._api_key, base_url=self._base_url, timeout=self._timeout)

    def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ProviderResult:
        if not self._api_key:
            raise ProviderError("OPENAI_API_KEY is not configured")

        openai_tools = self._convert_tools(tools)
        client = self._get_client()

        try:
            response = client.chat.completions.create(
                model=self._model,
                messages=messages,
                tools=openai_tools or None,
            )
        except Exception as exc:
            safe_message = self._sanitize_error(str(exc), self._api_key)
            self._logger.error("OpenAI-compatible request failed: %s", safe_message)
            raise ProviderError(f"OpenAI-compatible request failed: {safe_message}") from exc

        return self._parse_response(response)

    @staticmethod
    def _convert_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        converted = []
        for tool in tools:
            if not isinstance(tool, dict):
                continue
            func = tool.get("function", tool)
            if not isinstance(func, dict):
                continue
            converted.append({"type": "function", "function": func})
        return converted

    @staticmethod
    def _parse_response(response: Any) -> ProviderResult:
        raw: dict[str, Any] = {"model": getattr(response, "model", None)}
        choice = _safe_get_choice(response)
        if choice is None:
            return ProviderResult(raw=raw, reply=None, tool_calls=[])

        message = getattr(choice, "message", None)
        if message is None:
            return ProviderResult(raw=raw, reply=None, tool_calls=[])

        reply = getattr(message, "content", None)
        raw["reply"] = reply

        tool_calls = getattr(message, "tool_calls", None)
        parsed_tool_calls: list[dict[str, Any]] = []
        if tool_calls:
            for tc in tool_calls:
                function = getattr(tc, "function", None)
                if function is None:
                    continue
                name = getattr(function, "name", None)
                arguments_str = getattr(function, "arguments", None)
                if not name:
                    continue
                arguments = OpenAICompatibleChatProvider._parse_arguments(arguments_str)
                if arguments is None:
                    continue
                parsed_tool_calls.append({"name": name, "arguments": arguments})

        raw["tool_calls"] = parsed_tool_calls
        return ProviderResult(raw=raw, reply=reply, tool_calls=parsed_tool_calls)

    @staticmethod
    def _parse_arguments(arguments_str: Any) -> Optional[dict[str, Any]]:
        if isinstance(arguments_str, dict):
            return arguments_str
        if not isinstance(arguments_str, str):
            return None
        try:
            parsed = json.loads(arguments_str)
            if not isinstance(parsed, dict):
                return None
            return parsed
        except Exception:
            return None

    @staticmethod
    def _sanitize_error(message: str, api_key: Optional[str] = None) -> str:
        if api_key and api_key in message:
            message = message.replace(api_key, "***")
        return message


def _safe_get_choice(response: Any) -> Optional[Any]:
    choices = getattr(response, "choices", None)
    if not choices or not isinstance(choices, list):
        return None
    return choices[0]


class ProviderRegistry:
    def __init__(self):
        self._providers: dict[str, BaseChatProvider] = {}
        self._default_provider_id: Optional[str] = None

    def register(self, provider: BaseChatProvider) -> None:
        if provider.provider_id in self._providers:
            raise ProviderError(f"Provider '{provider.provider_id}' is already registered")
        self._providers[provider.provider_id] = provider
        if self._default_provider_id is None and provider.enabled:
            self._default_provider_id = provider.provider_id

    def get(self, provider_id: str) -> Optional[BaseChatProvider]:
        return self._providers.get(provider_id)

    def set_default(self, provider_id: str) -> None:
        if provider_id not in self._providers:
            raise ProviderError(f"Provider '{provider_id}' is not registered")
        self._default_provider_id = provider_id

    def get_default(self) -> Optional[BaseChatProvider]:
        if self._default_provider_id is None:
            return self.get_first_enabled()
        provider = self._providers.get(self._default_provider_id)
        if provider is None or not provider.enabled:
            return self.get_first_enabled()
        return provider

    def get_first_enabled(self) -> Optional[BaseChatProvider]:
        for provider in self._providers.values():
            if provider.enabled:
                return provider
        return None

    def list_by_capability(self, capability: str) -> list[BaseChatProvider]:
        return [p for p in self._providers.values() if p.enabled and p.has_capability(capability)]

    def route(self, provider_id: Optional[str] = None) -> Optional[BaseChatProvider]:
        if provider_id is None:
            return self.get_default()
        provider = self.get(provider_id)
        if provider is not None and provider.enabled:
            return provider
        return self.get_first_enabled()


def create_default_registry(settings: Optional[Settings] = None) -> ProviderRegistry:
    settings = settings or get_settings()
    registry = ProviderRegistry()
    registry.register(FakeChatProvider(provider_id="fake", model="fake-chat"))

    if settings.LLM_PROVIDER == "openai_compatible":
        try:
            registry.register(
                OpenAICompatibleChatProvider(
                    provider_id=settings.OPENAI_COMPATIBLE_PROVIDER_ID,
                    model=settings.OPENAI_MODEL,
                )
            )
        except Exception:
            pass
        if settings.LLM_DEFAULT_PROVIDER_ID == settings.OPENAI_COMPATIBLE_PROVIDER_ID:
            registry.set_default(settings.OPENAI_COMPATIBLE_PROVIDER_ID)
        else:
            registry.set_default(settings.LLM_DEFAULT_PROVIDER_ID)
    else:
        registry.set_default(settings.LLM_DEFAULT_PROVIDER_ID)

    return registry
