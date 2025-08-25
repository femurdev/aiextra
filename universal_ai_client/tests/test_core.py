"""Unit tests for core components using mocks"""
import asyncio
import pytest
from universal_ai_client import UniversalClient, ProviderConfig
from universal_ai_client import backends


@pytest.mark.asyncio
async def test_generate_and_cache():
    providers = [
        ProviderConfig(name="openai", backend=backends.MockOpenAIBackend(), default_model="gpt-4"),
    ]
    client = UniversalClient(providers=providers)
    session = "s1"
    res1 = await client.generate(session, provider="openai", user_message="hi", stream=False)
    res2 = await client.generate(session, provider="openai", user_message="hi", stream=False)
    assert res1.text == res2.text


@pytest.mark.asyncio
async def test_streaming():
    providers = [
        ProviderConfig(name="claude", backend=backends.MockClaudeBackend(), default_model="claude-v1"),
    ]
    client = UniversalClient(providers=providers)
    session = "s2"
    tokens = []

    async def on_token(token):
        tokens.append(token.token)

    client.middleware.add_hook("on_token", on_token)
    res = await client.generate(session, provider="claude", user_message="stream me", stream=True)
    assert len(tokens) > 0
    assert res.text == "".join(tokens)


@pytest.mark.asyncio
async def test_tool_registration_and_restriction():
    providers = [ProviderConfig(name="local", backend=backends.LocalModelBackend())]
    client = UniversalClient(providers=providers)
    client.register_tool({"name": "echo", "description": "echo", "parameters": {}})
    assert "echo" in client.list_tools()

    # try calling tool (no implementation) -> should raise
    with pytest.raises(RuntimeError):
        client.tool_registry.call("echo", msg="x")
