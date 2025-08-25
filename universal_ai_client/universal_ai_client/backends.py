"""Backends for OpenAI, Claude, and local models (mocked/simple)
This file provides simple implementations/mocks to illustrate plugging in providers.
"""
from typing import List, Callable, Any, Optional
import asyncio
import random

from .core import BaseBackend, Message, Response, StreamToken


class MockOpenAIBackend:
    name = "openai"

    async def generate(self, messages: List[Message], model: Optional[str] = None, temperature: float = 0.0, allowed_tools: Optional[List[str]] = None, api_key: Optional[str] = None) -> Response:
        # simple mock: return reversed user message
        text = "".join([m.content for m in messages if m.role == "user"]) + " [OpenAI Mock Response]"
        return Response(text=text, raw={"model": model})

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], None], model: Optional[str] = None, temperature: float = 0.0, allowed_tools: Optional[List[str]] = None, api_key: Optional[str] = None):
        text = "".join([m.content for m in messages if m.role == "user"]) + " [OpenAI Stream]"
        for i, ch in enumerate(text):
            await asyncio.sleep(0.01)
            await on_token(StreamToken(token=ch, index=i, provider=self.name))


class MockClaudeBackend:
    name = "claude"

    async def generate(self, messages: List[Message], model: Optional[str] = None, temperature: float = 0.0, allowed_tools: Optional[List[str]] = None, api_key: Optional[str] = None) -> Response:
        text = "Claude says: " + " ".join([m.content for m in messages if m.role == "user"]) + " [Claude Mock]"
        return Response(text=text, raw={"model": model})

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], None], model: Optional[str] = None, temperature: float = 0.0, allowed_tools: Optional[List[str]] = None, api_key: Optional[str] = None):
        text = "Claude says: " + " ".join([m.content for m in messages if m.role == "user"]) + " [Claude Stream]"
        for i, ch in enumerate(text):
            await asyncio.sleep(0.01)
            await on_token(StreamToken(token=ch, index=i, provider=self.name))


class LocalModelBackend:
    name = "local"

    async def generate(self, messages: List[Message], model: Optional[str] = None, temperature: float = 0.0, allowed_tools: Optional[List[str]] = None, api_key: Optional[str] = None) -> Response:
        # trivial local echo
        text = "Local model response: " + "; ".join([f"{m.role}:{m.content}" for m in messages])
        return Response(text=text, raw={"model": model})

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], None], model: Optional[str] = None, temperature: float = 0.0, allowed_tools: Optional[List[str]] = None, api_key: Optional[str] = None):
        text = "Local model response: " + "; ".join([f"{m.role}:{m.content}" for m in messages])
        for i, ch in enumerate(text):
            await asyncio.sleep(0.005)
            await on_token(StreamToken(token=ch, index=i, provider=self.name))


class MockToolLoopBackend:
    """A mock backend that requests a tool call by returning a JSON instruction on first call,
    then returns a final response after the tool result message is present in the conversation.
    Expected flow: if there's a message with role 'tool' in messages, return final text; otherwise request tool.
    """
    name = "toolloop"

    async def generate(self, messages: List[Message], model: Optional[str] = None, **kwargs) -> Response:
        # If there's any message with role 'tool', return a final response
        has_tool = any(m.role == 'tool' for m in messages)
        if not has_tool:
            # request a tool call
            return Response(text='{"tool":"echo","args":{"msg":"hello"}}', raw={})
        else:
            # find the tool message content
            tool_msgs = [m for m in messages if m.role == 'tool']
            last = tool_msgs[-1].content
            return Response(text=f"Final answer after tool: {last}", raw={})

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], None], **kwargs):
        # Not used in tool loop tests
        text = await self.generate(messages)
        for i, ch in enumerate(text.text):
            await asyncio.sleep(0.001)
            await on_token(StreamToken(token=ch, index=i, provider=self.name))
