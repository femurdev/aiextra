# universal_ai_client/backends_mock.py
import asyncio
from typing import List, Callable, Any
from .core import Message, Response, StreamToken

class MockOpenAIBackend:
    def __init__(self, name="mock-openai"):
        self.name = name

    async def generate(self, messages: List[Message], model=None, **kwargs) -> Response:
        # Simulate some work
        await asyncio.sleep(0.05)
        text = "MockOpenAI: " + messages[-1].content[::-1]  # silly transform
        return Response(text=text, provider=self.name, model=model)

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], Any], model=None, **kwargs):
        # Simulated token stream
        content = "Hello from MockOpenAI streaming."
        for i, ch in enumerate(content):
            await asyncio.sleep(0.01)
            token = StreamToken(token=ch, index=i, provider=self.name)
            res = on_token(token)
            if asyncio.iscoroutine(res):
                await res

class MockLocalBackend:
    def __init__(self, name="mock-local"):
        self.name = name

    async def generate(self, messages, model=None, **kwargs):
        await asyncio.sleep(0.02)
        return Response(text="LocalModel: " + messages[-1].content.upper(), provider=self.name, model=model)

    async def stream(self, messages, on_token, model=None, **kwargs):
        content = "LOCAL_STREAM"
        for i, ch in enumerate(content):
            await asyncio.sleep(0.02)
            token = StreamToken(token=ch, index=i, provider=self.name)
            res = on_token(token)
            if asyncio.iscoroutine(res):
                await res
