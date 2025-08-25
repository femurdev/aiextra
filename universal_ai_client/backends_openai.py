# universal_ai_client/backends_openai.py
import asyncio
import time
from typing import Any, Callable, List, Optional
from .core import Message, Response, StreamToken
from .token_normalizer import TokenNormalizer

class OpenAIBackendMock:
    """Lightweight adapter skeleton with streaming controls (mocked behavior).
    Replace with real SDK calls (openai.ChatCompletion.acreate / stream=True) for production.
    """
    def __init__(self, name: str = "openai-mock"):
        self.name = name

    async def generate(self, messages: List[Message], model: Optional[str] = None, **kwargs) -> Response:
        # Simulate all-in-one generate (mock)
        await asyncio.sleep(0.02)
        text = f"OpenAI[{model}]: " + messages[-1].content[::-1]
        return Response(text=text, provider=self.name, model=model)

    async def stream(self,
                     messages: List[Message],
                     on_token: Callable[[StreamToken], Any],
                     model: Optional[str] = None,
                     max_stream_tokens: Optional[int] = None,
                     total_timeout: Optional[float] = None,
                     chunk_size: int = 1,
                     **kwargs):
        # Mocked streaming that yields characters with chunking and respects max_stream_tokens and total_timeout
        content = "Mocked OpenAI streaming response for: " + messages[-1].content
        normalizer = TokenNormalizer()
        start = time.time()
        sent = 0
        i = 0
        while i < len(content):
            if total_timeout and (time.time() - start) > total_timeout:
                break
            # chunk
            chunk = content[i:i+chunk_size]
            i += chunk_size
            # simulate network/time
            await asyncio.sleep(0.005)
            for ch in chunk:
                if max_stream_tokens is not None and sent >= max_stream_tokens:
                    return
                sent += 1
                token = StreamToken(token=ch, index=sent-1, provider=self.name)
                res = on_token(token)
                if asyncio.iscoroutine(res):
                    await res

# Note: This is a mocked adapter. To implement a real one, create a similar class that
# calls openai.ChatCompletion.acreate / create with stream=True, parse deltas, and call on_token(StreamToken(...)).
