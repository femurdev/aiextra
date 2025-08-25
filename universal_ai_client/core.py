# universal_ai_client/core.py
import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .middleware import MiddlewareManager
from .token_normalizer import TokenNormalizer
from .tools import ToolRegistry
from .cache import SimpleCache
from .auditor import FileAuditor
from .utils import async_retry_with_backoff

# Models
@dataclass
class Message:
    role: str
    content: str

@dataclass
class Response:
    text: str
    provider: str
    model: Optional[str] = None
    finish_reason: Optional[str] = None
    tokens: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class StreamToken:
    token: str
    index: int
    provider: str
    metadata: Dict[str, Any] = field(default_factory=dict)

# ProviderConfig and BaseBackend are simple holders / contracts
@dataclass
class ProviderConfig:
    name: str
    backend: Any  # instance implementing generate()/stream()
    default_model: Optional[str] = None

class UniversalClient:
    def __init__(self, providers: List[ProviderConfig]):
        self.providers: Dict[str, ProviderConfig] = {p.name: p for p in providers}
        self.middleware = MiddlewareManager()
        self.tool_registry = ToolRegistry()
        self.cache = SimpleCache()
        self.auditor = FileAuditor("audits.log")
        self.sessions: Dict[str, List[Message]] = {}
        self._token_normalizer = TokenNormalizer()

    # Session helpers
    def _append_message(self, session_id: str, role: str, content: str):
        self.sessions.setdefault(session_id, []).append(Message(role=role, content=content))

    def reset_session(self, session_id: str):
        self.sessions.pop(session_id, None)

    # Async generate API
    async def generate(self,
                       session_id: str,
                       provider: str,
                       user_message: str,
                       stream: bool = False,
                       stateless: bool = False,
                       allowed_tools: Optional[List[str]] = None,
                       **kwargs) -> Response:
        if provider not in self.providers:
            raise ValueError(f"Unknown provider: {provider}")
        cfg = self.providers[provider]
        backend = cfg.backend
        model = kwargs.get("model", cfg.default_model)

        # Pre-send hooks
        await self.middleware.run_hook("on_message_start", session_id=session_id, provider=provider, message=user_message)

        # Manage session
        if not stateless:
            self._append_message(session_id, "user", user_message)

        # Simple cache key
        cache_key = None
        if not stream:
            cache_key = f"{provider}:{model}:{user_message}"
            cached = self.cache.get(cache_key)
            if cached:
                await self.middleware.run_hook("on_message_end", session_id=session_id, provider=provider, response=cached)
                return Response(**cached)

        if stream:
            # Streaming path: return final Response when complete
            final_text = []
            idx = 0
            normalizer = TokenNormalizer()
            async def on_token(token: StreamToken):
                nonlocal idx
                # Normalize and emit via middleware
                norm = normalizer.feed(token.token)
                if norm:
                    await self.middleware.run_hook("on_token", session_id=session_id, token=StreamToken(token=norm, index=idx, provider=provider))
                    final_text.append(norm)
                    idx += 1
            await backend.stream([Message(role="user", content=user_message)], on_token=on_token, model=model, **kwargs)
            text = "".join(final_text)
            resp = Response(text=text, provider=provider, model=model)
        else:
            # All-in-one
            resp = await backend.generate([Message(role="user", content=user_message)], model=model, **kwargs)

        # Post-send hooks
        await self.middleware.run_hook("on_message_end", session_id=session_id, provider=provider, response=resp)

        # Cache & audit
        if cache_key and isinstance(resp, Response):
            self.cache.set(cache_key, resp.__dict__, ttl=60)
        try:
            self.auditor.audit({"session_id": session_id, "provider": provider, "request": user_message, "response": resp.__dict__, "ts": time.time()})
        except Exception:
            # auditing should not fail a request
            pass

        if not stateless:
            self._append_message(session_id, "assistant", resp.text)

        return resp

    # Sync wrapper convenience
    def generate_sync(self, *args, **kwargs) -> Response:
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            # Running in existing loop; use asyncio.run_coroutine_threadsafe
            coro = self.generate(*args, **kwargs)
            fut = asyncio.run_coroutine_threadsafe(coro, loop)
            return fut.result()
        else:
            return asyncio.get_event_loop().run_until_complete(self.generate(*args, **kwargs))

    # Convenience: register provider
    def register_provider(self, cfg: ProviderConfig):
        self.providers[cfg.name] = cfg

    # Tool helpers proxy
    def register_tool(self, schema: Dict[str, Any]):
        self.tool_registry.register(schema)
