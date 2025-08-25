"""Core client and provider configuration"""
from typing import Any, Callable, Dict, List, Optional, Protocol, Union
import asyncio
import time
import random
import inspect
import json
import hashlib

from .tools import ToolRegistry, Tool
from .middleware import MiddlewareManager
from .cache import SimpleCache
from .utils import retry_with_backoff, normalize_error


class ProviderConfig:
    def __init__(self, name: str, backend: "BaseBackend", api_key: Optional[str] = None, default_model: Optional[str] = None):
        self.name = name
        self.backend = backend
        self.api_key = api_key
        self.default_model = default_model


class Message:
    def __init__(self, role: str, content: str, metadata: Optional[Dict[str, Any]] = None):
        self.role = role
        self.content = content
        self.metadata = metadata or {}


class Response:
    def __init__(self, text: str, raw: Any = None, provider: Optional[str] = None, finish_reason: Optional[str] = None):
        self.text = text
        self.raw = raw
        self.provider = provider
        self.finish_reason = finish_reason


class StreamToken:
    def __init__(self, token: str, index: int, provider: Optional[str] = None):
        self.token = token
        self.index = index
        self.provider = provider


class BaseBackend(Protocol):
    name: str

    async def generate(self, messages: List[Message], **kwargs) -> Response: ...

    async def stream(self, messages: List[Message], on_token: Callable[[StreamToken], None], **kwargs): ...


def _make_cache_key(provider: str, model: Optional[str], user_message: str, messages: List[Message]) -> str:
    # create a deterministic hash of the conversation + request parameters
    parts = [provider or "", model or "", user_message or ""]
    for m in messages:
        parts.append(f"{m.role}:{m.content}")
    raw = "||".join(parts)
    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"cache:{h}"


class UniversalClient:
    def __init__(self, providers: List[ProviderConfig], cache: Optional[SimpleCache] = None):
        self.providers = {p.name: p for p in providers}
        self.tool_registry = ToolRegistry()
        self.middleware = MiddlewareManager()
        self.cache = cache or SimpleCache()
        self.conversations: Dict[str, List[Message]] = {}

    def register_tool(self, tool_json: Dict):
        tool = Tool.from_json(tool_json)
        self.tool_registry.register(tool)

    def list_tools(self):
        return self.tool_registry.list_tools()

    def reset_conversation(self, session_id: str):
        self.conversations[session_id] = []

    def append_message(self, session_id: str, role: str, content: str, metadata: Optional[Dict] = None):
        self.conversations.setdefault(session_id, []).append(Message(role, content, metadata))

    async def call_tool(self, tool_name: str, timeout: Optional[float] = 5.0, **kwargs) -> Any:
        """Call a registered tool by name. Supports async and sync tool implementations.
        Runs middleware hooks on_tool_call_start and on_tool_call_end.
        Supports a timeout (seconds) to protect the event loop. If the tool is synchronous it will run
        in the thread pool executor.
        """
        await self.middleware.run_hook("on_tool_call_start", tool_name=tool_name, args=kwargs)
        try:
            tool = self.tool_registry.get(tool_name)
            func = tool.func
            if func is None:
                raise RuntimeError("Tool has no implementation")

            # If coro function, await with timeout
            if inspect.iscoroutinefunction(func):
                if timeout is not None:
                    result = await asyncio.wait_for(func(**kwargs), timeout=timeout)
                else:
                    result = await func(**kwargs)
            else:
                # run sync function in executor and await with timeout
                loop = asyncio.get_event_loop()

                def run_sync():
                    return func(**kwargs)

                fut = loop.run_in_executor(None, run_sync)
                if timeout is not None:
                    result = await asyncio.wait_for(fut, timeout=timeout)
                else:
                    result = await fut

            await self.middleware.run_hook("on_tool_call_end", tool_name=tool_name, result=result)
            return result
        except Exception as e:
            err = normalize_error(e)
            await self.middleware.run_hook("on_tool_call_end", tool_name=tool_name, error=err)
            raise

    async def generate(self, session_id: str, provider: str, user_message: str, model: Optional[str] = None, temperature: float = 0.0, stream: bool = False, allowed_tools: Optional[List[str]] = None, stateless: bool = False, fallback_providers: Optional[List[str]] = None, skip_tool_loop: bool = False) -> Union[Response, None]:
        # prepare messages
        if stateless:
            messages = [Message("user", user_message)]
        else:
            messages = list(self.conversations.get(session_id, [])) + [Message("user", user_message)]

        # tool whitelist enforcement
        if allowed_tools is not None:
            for t in allowed_tools:
                if t not in self.tool_registry.tools:
                    raise RuntimeError(f"Tool '{t}' is not registered")

        cache_key = _make_cache_key(provider, model, user_message, messages)
        if not stream:
            cached = self.cache.get(cache_key)
            if cached:
                return cached

        # middleware on_message_start
        await self.middleware.run_hook("on_message_start", session_id=session_id, provider=provider, messages=messages)

        # providers list to try (primary + fallbacks)
        providers_to_try = [provider] + (fallback_providers or [])

        async def call_backend_for(pname: str):
            prov = self.providers[pname]
            if stream:
                # streaming
                tokens: List[str] = []

                async def on_token(tok: StreamToken):
                    tokens.append(tok.token)
                    await self.middleware.run_hook("on_token", token=tok)

                await prov.backend.stream(messages, on_token=on_token, model=model or prov.default_model, temperature=temperature, allowed_tools=allowed_tools, api_key=prov.api_key)
                text = "".join(tokens)
                resp = Response(text=text, raw=None, provider=prov.name)
            else:
                resp = await prov.backend.generate(messages, model=model or prov.default_model, temperature=temperature, allowed_tools=allowed_tools, api_key=prov.api_key)
                resp.provider = prov.name
            return resp

        # try providers with retry/backoff per provider
        last_error = None
        resp = None
        for pname in providers_to_try:
            if pname not in self.providers:
                last_error = normalize_error(RuntimeError(f"Provider '{pname}' not configured"))
                continue
            try:
                async def call():
                    return await call_backend_for(pname)

                resp = await retry_with_backoff(call)
                # success
                await self.middleware.run_hook("on_message_end", response=resp)
                if not stream:
                    self.cache.set(cache_key, resp)
                break
            except Exception as e:
                last_error = normalize_error(e)
                # try next provider
                continue

        if resp is None:
            await self.middleware.run_hook("on_message_end", response=None, error=last_error)
            raise RuntimeError(f"All providers failed: {last_error}")

        # append to conversation
        if not stateless and resp:
            self.append_message(session_id, "assistant", resp.text, {"provider": resp.provider})

        # optionally, handle tool loop if caller desires
        if not skip_tool_loop:
            # generate_with_tool_loop uses generate(skip_tool_loop=True) to avoid recursion
            return await self.generate_with_tool_loop(session_id, provider, user_message, model=model, temperature=temperature, allowed_tools=allowed_tools, stateless=stateless, fallback_providers=fallback_providers)

        return resp

    async def generate_with_tool_loop(self, session_id: str, provider: str, user_message: str, model: Optional[str] = None, temperature: float = 0.0, allowed_tools: Optional[List[str]] = None, stateless: bool = False, fallback_providers: Optional[List[str]] = None, max_tool_calls: int = 3) -> Response:
        """Generate while handling tool calls emitted by the model. The model should return a JSON object like {"tool":"name","args":{...}} to request a tool call. The tool's result is appended as a 'tool' role message and the model is called again. This loop continues until no tool call is requested or max_tool_calls is reached."""
        # initial call: get a raw response without auto tool loop to inspect for tool calls
        resp = await self.generate(session_id, provider, user_message, model=model, temperature=temperature, stream=False, allowed_tools=allowed_tools, stateless=stateless, fallback_providers=fallback_providers, skip_tool_loop=True)

        tool_calls = 0
        last_resp = resp
        while tool_calls < max_tool_calls:
            # try parse as JSON
            parsed = None
            try:
                parsed = json.loads(last_resp.text)
            except Exception:
                parsed = None

            if isinstance(parsed, dict) and parsed.get("tool"):
                tool_name = parsed.get("tool")
                args = parsed.get("args", {})
                # enforce whitelist
                if allowed_tools is not None and tool_name not in allowed_tools:
                    raise RuntimeError(f"Tool '{tool_name}' not allowed for this call")
                # call tool with timeout (default 5s)
                tool_result = await self.call_tool(tool_name, timeout=5.0, **args)
                # append tool result as a 'tool' role message
                tool_msg = json.dumps({"tool": tool_name, "result": tool_result})
                self.append_message(session_id, "tool", tool_msg, {"tool": tool_name})
                tool_calls += 1
                # call model again (skip tool loop to avoid recursion)
                last_resp = await self.generate(session_id, provider, user_message, model=model, temperature=temperature, stream=False, allowed_tools=allowed_tools, stateless=stateless, fallback_providers=fallback_providers, skip_tool_loop=True)
                continue
            else:
                break

        return last_resp

    # sync wrapper
    def generate_sync(self, *args, **kwargs):
        return asyncio.get_event_loop().run_until_complete(self.generate(*args, **kwargs))
