"""Transformers-based backend adapter for local/open-source models.
This adapter uses the `transformers` library. Install with `pip install transformers torch`.
It supports simple generate (all-in-one). Streaming is provided by chunking output.
"""
import asyncio
from typing import List, Callable, Optional

try:
    from transformers import pipeline
except Exception:
    pipeline = None

from .core import Message, Response, StreamToken


class TransformersBackend:
    name = "transformers"

    def __init__(self, model_name: str = "gpt2", device: Optional[int] = None):
        if pipeline is None:
            raise ImportError("transformers is required for TransformersBackend. Install with 'pip install transformers torch'")
        # text-generation pipeline
        self.model_name = model_name
        self.pipe = pipeline("text-generation", model=model_name, device=device)

    async def generate(self, messages: List[Message], model: Optional[str] = None, temperature: float = 0.7, max_length: int = 256, **kwargs) -> Response:
        loop = asyncio.get_event_loop()

        def do_call():
            prompt = "\n".join([f"{m.role}: {m.content}" for m in messages])
            out = self.pipe(prompt, max_length=max_length, do_sample=True, temperature=temperature, **kwargs)
            # out is a list of dicts with 'generated_text'
            text = out[0]["generated_text"]
            return text

        text = await loop.run_in_executor(None, do_call)
        return Response(text=text, raw={"model": self.model_name}, provider=self.name)

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], None], model: Optional[str] = None, temperature: float = 0.7, max_length: int = 256, chunk_size: int = 16, **kwargs):
        # generate synchronously then stream chunks
        resp = await self.generate(messages, model=model, temperature=temperature, max_length=max_length, **kwargs)
        idx = 0
        for i in range(0, len(resp.text), chunk_size):
            chunk = resp.text[i : i + chunk_size]
            await asyncio.sleep(0)  # yield
            await on_token(StreamToken(token=chunk, index=idx, provider=self.name))
            idx += 1
