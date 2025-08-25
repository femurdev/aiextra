"""Unit tests for OpenAIBackend (mocked openai)"""
import asyncio
import types
import pytest

from universal_ai_client.universal_ai_client.backends_openai import OpenAIBackend
from universal_ai_client.universal_ai_client.core import Message, StreamToken


@pytest.mark.asyncio
async def test_openai_generate_mock(monkeypatch):
    backend = OpenAIBackend.__new__(OpenAIBackend)
    # create a fake openai module with ChatCompletion.create
    fake_openai = types.SimpleNamespace()

    def chat_create(**kwargs):
        return {"choices": [{"message": {"content": "mocked response"}}]}

    fake_openai.ChatCompletion = types.SimpleNamespace(create=chat_create)
    backend.openai = fake_openai

    messages = [Message("user", "hello")]
    resp = await backend.generate(messages, model="gpt-test")
    assert resp.text == "mocked response"


@pytest.mark.asyncio
async def test_openai_stream_mock(monkeypatch):
    backend = OpenAIBackend.__new__(OpenAIBackend)
    fake_openai = types.SimpleNamespace()

    # define a streaming generator
    def stream_create(stream=True, **kwargs):
        async def gen_async():
            yield {"choices": [{"delta": {"content": "He"}}]}
            yield {"choices": [{"delta": {"content": "llo"}}]}
        # Return a sync generator to mimic SDK behavior
        async def ag():
            async for x in gen_async():
                yield x
        # Provide sync iterator by wrapping in an async-to-sync bridge
        class Iter:
            def __iter__(self):
                # return sync iterator that yields dicts
                # simulate chunked yield
                yield {"choices": [{"delta": {"content": "He"}}]}
                yield {"choices": [{"delta": {"content": "llo"}}]}
        return Iter()

    fake_openai.ChatCompletion = types.SimpleNamespace(create=stream_create)
    backend.openai = fake_openai

    messages = [Message("user", "stream test")]
    tokens = []

    async def on_token(tok: StreamToken):
        tokens.append(tok.token)

    await backend.stream(messages, on_token, model="gpt-test")
    # allow event loop to process callbacks scheduled via call_soon_threadsafe
    await asyncio.sleep(0.1)
    assert tokens  # got some tokens
    assert "He" in "".join(tokens) or "Hello" in "".join(tokens)
