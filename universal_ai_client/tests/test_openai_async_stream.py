"""Test OpenAIBackend async streaming behavior by mocking openai.ChatCompletion.acreate async generator."""
import asyncio
import types
import pytest

from universal_ai_client.universal_ai_client.backends_openai import OpenAIBackend
from universal_ai_client.universal_ai_client.core import Message, StreamToken


@pytest.mark.asyncio
async def test_openai_async_stream_mock(monkeypatch):
    backend = OpenAIBackend.__new__(OpenAIBackend)

    # create fake async generator for ChatCompletion.acreate
    async def async_gen():
        yield {"choices": [{"delta": {"content": "Hel"}}]}
        await asyncio.sleep(0)
        yield {"choices": [{"delta": {"content": "lo"}}]}

    class FakeChatCompletion:
        async def acreate(self, **kwargs):
            # return an async generator
            return async_gen()

    fake_openai = types.SimpleNamespace(ChatCompletion=FakeChatCompletion())
    backend.openai = fake_openai

    messages = [Message("user", "stream test")]
    tokens = []

    async def on_token(tok: StreamToken):
        tokens.append(tok.token)

    # call stream
    await backend.stream(messages, on_token, model="gpt-test")
    # let loop process any scheduled awaits
    await asyncio.sleep(0.01)

    assert tokens
    joined = "".join(tokens)
    assert "Hello" in joined or "Hel" in joined
