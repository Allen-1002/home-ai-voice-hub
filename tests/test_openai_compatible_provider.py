from unittest.mock import MagicMock

import pytest

from app.llm.providers import OpenAICompatibleChatProvider, ProviderError, ProviderResult


class FakeOpenAIClient:
    def __init__(self, response):
        self._response = response


class FakeCompletions:
    def __init__(self, response):
        self._response = response

    def create(self, **kwargs):
        return self._response


class FakeMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []


class FakeChoice:
    def __init__(self, message):
        self.message = message


class FakeResponse:
    def __init__(self, choices, model="fake-model"):
        self.choices = choices
        self.model = model


class FakeToolCall:
    def __init__(self, name, arguments):
        self.function = FakeFunction(name, arguments)


class FakeFunction:
    def __init__(self, name, arguments):
        self.name = name
        self.arguments = arguments


def test_missing_api_key_raises():
    provider = OpenAICompatibleChatProvider(
        provider_id="openai_compatible",
        model="gpt-test",
        api_key="",
        client=MagicMock(),
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.generate([{"role": "user", "content": "hello"}], [])
    assert "OPENAI_API_KEY" in str(exc_info.value)


def test_plain_reply_parsed():
    message = FakeMessage(content="你好，我在。")
    response = FakeResponse([FakeChoice(message)])
    client = FakeOpenAIClient(None)
    client.chat = MagicMock()
    client.chat.completions = FakeCompletions(response)

    provider = OpenAICompatibleChatProvider(
        provider_id="openai_compatible",
        model="gpt-test",
        api_key="test-key",
        client=client,
    )
    result = provider.generate([{"role": "user", "content": "hello"}], [])

    assert result.reply == "你好，我在。"
    assert result.tool_calls == []


def test_tool_calls_parsed_from_json_string():
    tool_call = FakeToolCall("turn_on_light", '{"room": "study", "light": "main"}')
    message = FakeMessage(content=None, tool_calls=[tool_call])
    response = FakeResponse([FakeChoice(message)])
    client = FakeOpenAIClient(None)
    client.chat = MagicMock()
    client.chat.completions = FakeCompletions(response)

    provider = OpenAICompatibleChatProvider(
        provider_id="openai_compatible",
        model="gpt-test",
        api_key="test-key",
        client=client,
    )
    result = provider.generate([{"role": "user", "content": "打开书房灯"}], [])

    assert result.reply is None
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0]["name"] == "turn_on_light"
    assert result.tool_calls[0]["arguments"] == {"room": "study", "light": "main"}


def test_invalid_json_arguments_skipped():
    tool_call = FakeToolCall("turn_on_light", "not-json")
    message = FakeMessage(content=None, tool_calls=[tool_call])
    response = FakeResponse([FakeChoice(message)])
    client = FakeOpenAIClient(None)
    client.chat = MagicMock()
    client.chat.completions = FakeCompletions(response)

    provider = OpenAICompatibleChatProvider(
        provider_id="openai_compatible",
        model="gpt-test",
        api_key="test-key",
        client=client,
    )
    result = provider.generate([{"role": "user", "content": "打开书房灯"}], [])

    assert result.tool_calls == []


def test_api_error_does_not_leak_key():
    class ExplodingCompletions:
        def create(self, **kwargs):
            raise Exception("request failed with sk-test-secret-key")

    client = FakeOpenAIClient(None)
    client.chat = MagicMock()
    client.chat.completions = ExplodingCompletions()

    provider = OpenAICompatibleChatProvider(
        provider_id="openai_compatible",
        model="gpt-test",
        api_key="sk-test-secret-key",
        client=client,
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.generate([{"role": "user", "content": "hello"}], [])
    assert "sk-test-secret-key" not in str(exc_info.value)
    assert "***" in str(exc_info.value) or "request failed" in str(exc_info.value)


def test_provider_does_not_execute_tools():
    tool_call = FakeToolCall("unlock_door", '{"room": "entrance"}')
    message = FakeMessage(content=None, tool_calls=[tool_call])
    response = FakeResponse([FakeChoice(message)])
    client = FakeOpenAIClient(None)
    client.chat = MagicMock()
    client.chat.completions = FakeCompletions(response)

    provider = OpenAICompatibleChatProvider(
        provider_id="openai_compatible",
        model="gpt-test",
        api_key="test-key",
        client=client,
    )
    result = provider.generate([{"role": "user", "content": "打开门锁"}], [])

    assert result.tool_calls[0]["name"] == "unlock_door"
    assert result.reply is None
