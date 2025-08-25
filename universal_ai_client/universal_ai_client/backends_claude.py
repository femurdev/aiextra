"""Anthropic/Claude backend adapter (optional). Uses the 'anthropic' package if installed,
otherwise falls back to simple requests. This adapter is illustrative; please set API keys and
verify API shapes for your environment.
"""
import asyncio
from typing import List, Callable, Optional

try:
    import anthropic
except Exception:
    anthropic = None

from .core import Message, Response, StreamToken


class ClaudeBackend:
    name = "claude"

    def __init__(self, api_key: Optional[str] = None):
        if anthropic is None:
            # we'll still allow construction but runtime will fail if used without package
            raise ImportError("anthropic package is required for ClaudeBackend. Install with 'pip install anthropic'")
        self.client = anthropic.Client(api_key)

    async def generate(self, messages: List[Message], model: Optional[str] = None, temperature: float = 0.0, **kwargs) -> Response:
        loop = asyncio.get_event_loop()

        def do_call():
            prompt = "\n".join([f"{m.role}: {m.content}" for m in messages])
            # Using Claude's completion API via anthropic
            resp = self.client.completions.create(model=model or "claude-v1", prompt=prompt, temperature=temperature, **kwargs)
            return resp

        raw = await loop.run_in_executor(None, do_call)
        # parse raw
        try:
            text = raw["completion"] if isinstance(raw, dict) and "completion" in raw else str(raw)
        except Exception:
            text = str(raw)
        return Response(text=text, raw=raw, provider=self.name)

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], None], model: Optional[str] = None, temperature: float = 0.0, **kwargs):
        # Anthropic streaming example - using their SDK's streaming if available
        loop = asyncio.get_event_loop()

        def run_stream():
            prompt = "\n".join([f"{m.role}: {m.content}" for m in messages])
            stream = self.client.completions.stream(model=model or "claude-v1", prompt=prompt, temperature=temperature, **kwargs)
            idx = 0
            for chunk in stream:
                try:
                    text = chunk.get("completion") or chunk.get("text") or str(chunk)
                except Exception:
                    text = str(chunk)
                # schedule token callbacks
                loop.call_soon_threadsafe(asyncio.ensure_future, on_token(StreamToken(text, idx, provider=self.name)))
                idx += 1

        await loop.run_in_executor(None, run_stream)
