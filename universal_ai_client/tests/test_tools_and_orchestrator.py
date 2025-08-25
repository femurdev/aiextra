"""Additional unit tests: tools, orchestrator, rate limiter"""
import pytest
import asyncio
from universal_ai_client import UniversalClient, ProviderConfig, Tool
from universal_ai_client import backends
from universal_ai_client.orchestrator import Orchestrator
from universal_ai_client.rate_limiter import AsyncRateLimiter


@pytest.mark.asyncio
async def test_tool_binding_and_call():
    providers = [ProviderConfig(name="local", backend=backends.LocalModelBackend())]
    client = UniversalClient(providers=providers)
    client.register_tool({"name": "echo", "description": "echo", "parameters": {"required": ["msg"]}})
    tool = client.tool_registry.get("echo")

    # bind implementation
    tool.bind(lambda msg: f"ECHO:{msg}")
    out = client.tool_registry.call("echo", msg="hello")
    assert out == "ECHO:hello"


@pytest.mark.asyncio
async def test_orchestrator_gather_and_vote():
    providers = [
        ProviderConfig(name="openai", backend=backends.MockOpenAIBackend()),
        ProviderConfig(name="claude", backend=backends.MockClaudeBackend()),
        ProviderConfig(name="local", backend=backends.LocalModelBackend()),
    ]
    client = UniversalClient(providers=providers)
    orch = Orchestrator(client)
    resps = await orch.gather("s3", ["openai", "claude", "local"], "hello")
    assert len(resps) == 3
    best = orch.majority_vote(resps)
    assert best is not None


def test_rate_limiter_basic():
    rl = AsyncRateLimiter(rate=2.0, capacity=2)

    async def use_limiter():
        async with rl:
            return True

    res = asyncio.get_event_loop().run_until_complete(use_limiter())
    assert res is True
