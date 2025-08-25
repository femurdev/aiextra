"""OpenAI backend adapter (async preferred, sync fallback).

This module provides generate() and stream() methods. Streaming uses TokenNormalizer
to avoid duplicated fragments when providers emit overlapping deltas.
"""
import asyncio
from typing import List, Callable, Optional, Any

from .core import Message, Response, StreamToken
from .token_normalizer import TokenNormalizer
from .utils import retry_with_backoff, normalize_error


class OpenAIBackend:
    name = "openai"

    def __init__(self, api_key: Optional[str] = None):
        try:
            import openai
        except Exception as e:
            raise ImportError("openai package is required for OpenAIBackend. Install with 'pip install openai'")
        self.openai = openai
        if api_key:
            self.openai.api_key = api_key

    async def generate(self, messages: List[Message], model: Optional[str] = None, temperature: float = 0.0, **kwargs) -> Response:
        loop = asyncio.get_event_loop()

        # prefer async SDK if available
        chatcomp = getattr(self.openai, 'ChatCompletion', None)
        if chatcomp and hasattr(chatcomp, 'acreate'):
            # use async API with provider-aware retry
            async def _acreate_call():
                return await chatcomp.acreate(model=model, messages=[{"role": m.role, "content": m.content} for m in messages], temperature=temperature, **kwargs)

            try:
                resp = await _acreate_call()
            except Exception as e:
                info = normalize_error(e, provider=self.name)
                if info.get("transient"):
                    # retry with backoff
                    resp = await retry_with_backoff(lambda: _acreate_call())
                else:
                    # permanent error -> propagate
                    raise

            # parse
            text = ""
            choices = getattr(resp, 'choices', None) or (resp.get('choices') if isinstance(resp, dict) else [])
            if choices and isinstance(choices, list):
                c0 = choices[0]
                if isinstance(c0, dict) and 'message' in c0:
                    text = c0['message'].get('content', '')
                elif isinstance(c0, dict) and 'text' in c0:
                    text = c0.get('text', '')
            return Response(text=text, raw=resp, provider=self.name)

        # fallback: run sync call in executor with provider-aware retry
        def do_call():
            payload = {"model": model, "messages": [{"role": m.role, "content": m.content} for m in messages], "temperature": temperature}
            payload.update(kwargs)
            try:
                return self.openai.ChatCompletion.create(**payload)
            except Exception:
                prompt = "\n".join([f"{m.role}: {m.content}" for m in messages])
                return self.openai.Completion.create(model=model, prompt=prompt, temperature=temperature, **kwargs)

        async def _sync_call_wrapper():
            try:
                return await loop.run_in_executor(None, do_call)
            except Exception as e:
                info = normalize_error(e, provider=self.name)
                if info.get("transient"):
                    # rethrow to let retry_with_backoff handle via wrapper
                    raise
                else:
                    # permanent -> re-raise
                    raise

        try:
            raw = await loop.run_in_executor(None, do_call)
        except Exception as e:
            info = normalize_error(e, provider=self.name)
            if info.get("transient"):
                # attempt retry via retry_with_backoff which will call our sync wrapper
                raw = await retry_with_backoff(lambda: _sync_call_wrapper())
            else:
                raise

        text = ""
        try:
            choices = raw.get("choices", [])
            if choices and "message" in choices[0]:
                text = choices[0]["message"]["content"]
            elif choices and "text" in choices[0]:
                text = choices[0]["text"]
            else:
                text = str(raw)
        except Exception:
            text = str(raw)
        return Response(text=text, raw=raw, provider=self.name)

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], None], model: Optional[str] = None, temperature: float = 0.0, **kwargs):
        """Attempt to use async streaming if available; otherwise run sync stream in executor and bridge tokens.

        This implementation uses TokenNormalizer to avoid duplicating overlapping fragments.
        """
        # If async ChatCompletion.acreate with stream=True returns an async generator, use it
        chatcomp = getattr(self.openai, 'ChatCompletion', None)
        if chatcomp and hasattr(chatcomp, 'acreate'):
            try:
                # acreate returns either an object with async iter or an async generator when stream=True
                resp_agen = await chatcomp.acreate(model=model, messages=[{"role": m.role, "content": m.content} for m in messages], temperature=temperature, stream=True, **kwargs)
                # If resp_agen supports async iteration
                if hasattr(resp_agen, '__aiter__'):
                    idx = 0
                    normalizer = TokenNormalizer()
                    async for chunk in resp_agen:
                        # chunk may be dict-like
                        choices = None
                        try:
                            choices = getattr(chunk, 'choices', None) or (chunk.get('choices') if isinstance(chunk, dict) else None)
                        except Exception:
                            choices = None
                        if choices:
                            for ch in choices:
                                # try to extract delta content
                                if isinstance(ch, dict):
                                    delta = ch.get('delta') or {}
                                    content = delta.get('content')
                                    if content:
                                        norm = normalizer.normalize(content)
                                        if norm:
                                            await on_token(StreamToken(norm, idx, provider=self.name))
                                            idx += 1
                                            continue
                                    # older style
                                    text = ch.get('text')
                                    if text:
                                        norm = normalizer.normalize(text)
                                        if norm:
                                            await on_token(StreamToken(norm, idx, provider=self.name))
                                            idx += 1
                                            continue
                                else:
                                    # fallback chunk representation
                                    s = str(ch)
                                    norm = normalizer.normalize(s)
                                    if norm:
                                        await on_token(StreamToken(norm, idx, provider=self.name))
                                        idx += 1
                        else:
                            # fallback: emit chunk as string
                            s = str(chunk)
                            norm = normalizer.normalize(s)
                            if norm:
                                await on_token(StreamToken(norm, 0, provider=self.name))
                    return
            except Exception:
                # fall back to sync streaming
                pass

        # fallback: sync streaming
        loop = asyncio.get_event_loop()

        def run_stream():
            payload = {"model": model, "messages": [{"role": m.role, "content": m.content} for m in messages], "temperature": temperature}
            payload.update(kwargs)
            stream = self.openai.ChatCompletion.create(stream=True, **payload)
            idx = 0
            normalizer = TokenNormalizer()
            for chunk in stream:
                try:
                    choices = chunk.get("choices", [])
                    for ch in choices:
                        delta = ch.get("delta", {})
                        content = delta.get("content")
                        if content:
                            new = normalizer.normalize(content)
                            if new:
                                # schedule token callback in event loop
                                loop.call_soon_threadsafe(asyncio.ensure_future, on_token(StreamToken(new, idx, provider=self.name)))
                                idx += 1
                        else:
                            text = ch.get("text")
                            if text:
                                new = normalizer.normalize(text)
                                if new:
                                    loop.call_soon_threadsafe(asyncio.ensure_future, on_token(StreamToken(new, idx, provider=self.name)))
                                    idx += 1
                except Exception:
                    s = str(chunk)
                    new = normalizer.normalize(s)
                    if new:
                        loop.call_soon_threadsafe(asyncio.ensure_future, on_token(StreamToken(new, idx, provider=self.name)))
                        idx += 1

        await loop.run_in_executor(None, run_stream)
