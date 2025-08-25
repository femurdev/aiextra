"""Test for tool timeout behavior in UniversalClient.call_tool"""
import asyncio
import pytest
from universal_ai_client import UniversalClient, ProviderConfig
from universal_ai_client import backends


@pytest.mark.asyncio
async def test_tool_timeout():
    providers = [ProviderConfig(name="local", backend=backends.LocalModelBackend())]
    client = UniversalClient(providers=providers)

    # register a tool that sleeps
    client.register_tool({"name": "slow", "description": "slow tool", "parameters": {}})

    def slow_tool(seconds: int = 2):
        import time
        time.sleep(seconds)
        return "done"

    client.tool_registry.get("slow").bind(slow_tool)

    # call with timeout shorter than sleep -> should raise asyncio.TimeoutError
    with pytest.raises(asyncio.TimeoutError):
        await client.call_tool("slow", timeout=0.1, seconds=1)
