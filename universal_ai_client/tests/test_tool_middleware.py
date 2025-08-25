"""Tests for tool-invocation middleware behavior (auditing, whitelist, rate-limits)"""
import asyncio
import pytest

from universal_ai_client import UniversalClient, ProviderConfig
from universal_ai_client import backends
from universal_ai_client import make_tool_invocation_middleware


@pytest.mark.asyncio
async def test_tool_middleware_calls_tool_and_audits():
    # setup providers with MockToolLoopBackend which requests a tool call
    providers = [ProviderConfig(name="toolloop", backend=backends.MockToolLoopBackend())]
    client = UniversalClient(providers=providers)

    # register echo tool and bind implementation
    client.register_tool({"name": "echo", "description": "echo tool", "parameters": {"required": ["msg"]}})
    tool = client.tool_registry.get("echo")
    tool.bind(lambda msg: f"ECHO:{msg}")

    # auditor sink
    audits = []
    def auditor(entry):
        audits.append(entry)

    # add middleware with whitelist and auditor
    mw = make_tool_invocation_middleware(client, allowed_tools=["echo"], auditor=auditor)
    client.middleware.add_hook("on_message_end", mw)

    # run generate which triggers toolloop backend that requests 'echo' tool
    session = "s-tool"
    res = await client.generate(session, provider="toolloop", user_message="start", stream=False)

    # After middleware, a tool call should have been audited and a tool message appended
    assert len(audits) == 1
    assert audits[0]["tool"] == "echo"
    # Check conversation contains tool message
    conv = client.conversations.get(session, [])
    assert any(m.role == "tool" for m in conv)
    # Final response should include 'Final answer' as per MockToolLoopBackend
    assert "Final answer" in res.text


@pytest.mark.asyncio
async def test_tool_middleware_whitelist_block():
    providers = [ProviderConfig(name="toolloop", backend=backends.MockToolLoopBackend())]
    client = UniversalClient(providers=providers)

    # register a different tool but do not allow it
    client.register_tool({"name": "other", "description": "other tool", "parameters": {}})
    client.tool_registry.get("other").bind(lambda: "x")

    audits = []
    def auditor(entry):
        audits.append(entry)

    mw = make_tool_invocation_middleware(client, allowed_tools=["not_registered"], auditor=auditor)
    client.middleware.add_hook("on_message_end", mw)

    session = "s-tool2"
    # This should not raise, but middleware will not call the tool due to whitelist
    res = await client.generate(session, provider="toolloop", user_message="start", stream=False)

    # No audits since tool not allowed
    assert audits == []
    # No tool messages appended
    conv = client.conversations.get(session, [])
    assert not any(m.role == "tool" for m in conv)
