"""Middleware hooks for lifecycle events and middleware helpers

Provides make_tool_invocation_middleware which robustly extracts JSON tool-call requests
from model text (supports inline JSON or fenced blocks), enforces whitelist, performs auditing,
and safely calls tools via client.call_tool.
"""
from typing import Callable, Dict, Any, Coroutine, Optional
import asyncio
import json
import re
import logging

from .rate_limiter import AsyncRateLimiter


class MiddlewareManager:
    def __init__(self):
        self.hooks: Dict[str, Callable[..., Coroutine]] = {}

    def add_hook(self, name: str, coro: Callable[..., Coroutine]):
        self.hooks[name] = coro

    async def run_hook(self, name: str, *args, **kwargs):
        if name in self.hooks:
            try:
                return await self.hooks[name](*args, **kwargs)
            except Exception:
                # do not propagate middleware errors
                logging.exception(f"Middleware hook {name} failed")
                return None
        return None


# Helper to extract JSON object from free text. Supports inline JSON and fenced ```json``` blocks.
_JSON_BLOCK_RE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def _find_balanced_brace_substring(s: str) -> Optional[str]:
    start = s.find('{')
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(s)):
        ch = s[i]
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return s[start:i+1]
    return None


def _extract_json_from_text(text: str) -> Optional[dict]:
    if not text:
        return None
    # try fenced JSON block first
    m = _JSON_BLOCK_RE.search(text)
    candidate = None
    if m:
        candidate = m.group(1)
    else:
        # try to find a balanced JSON substring
        candidate = _find_balanced_brace_substring(text)
    if not candidate:
        return None
    try:
        return json.loads(candidate)
    except Exception:
        # best-effort: try to sanitize common issues (single quotes -> double, trailing commas)
        try:
            s = candidate.replace("'", '"')
            s = re.sub(r",\s*}\s*", "}", s)
            return json.loads(s)
        except Exception:
            return None


def make_tool_invocation_middleware(client, allowed_tools: Optional[list] = None, max_tool_calls: int = 3, auditor: Optional[Callable[[dict], None]] = None, tool_rate_limits: Optional[Dict[str, Dict[str, Any]]] = None):
    """Returns an async hook function that can be registered as 'on_message_end'.

    Behavior:
    - Inspects response.text for a JSON tool-call request: {"tool":"name","args":{...}}
      Supports fenced ```json``` blocks or inline JSON.
    - Enforces allowed_tools whitelist if provided.
    - Calls client.call_tool(tool, **args), appends tool result as a 'tool' role message,
      then re-invokes the model (skip_tool_loop=True) to obtain updated response.
    - Repeats up to max_tool_calls times.
    - Auditor (optional): callable receiving a dict with audit info per tool call.
    - tool_rate_limits: optional mapping {tool_name: {"rate": float, "capacity": int}}
      to enforce per-tool async rate limiting using AsyncRateLimiter.
    """

    # prepare limiters
    limiters: Dict[str, AsyncRateLimiter] = {}
    if tool_rate_limits:
        for tname, cfg in tool_rate_limits.items():
            rate = cfg.get("rate", 1.0)
            capacity = cfg.get("capacity", None)
            limiters[tname] = AsyncRateLimiter(rate=rate, capacity=capacity)

    async def on_message_end(response=None, session_id=None, **kwargs):
        if response is None or not getattr(response, "text", None):
            return None
        calls = 0
        last_resp = response
        while calls < max_tool_calls:
            parsed = _extract_json_from_text(last_resp.text)
            if isinstance(parsed, dict) and parsed.get("tool"):
                tool_name = parsed.get("tool")
                args = parsed.get("args", {}) or {}
                # enforce whitelist
                if allowed_tools is not None and tool_name not in allowed_tools:
                    logging.warning(f"Tool '{tool_name}' requested but not allowed by middleware")
                    if auditor:
                        auditor({"session_id": session_id, "tool": tool_name, "allowed": False})
                    break

                # rate limit if configured
                limiter = limiters.get(tool_name)
                if limiter is not None:
                    try:
                        await limiter.acquire()
                    except Exception:
                        logging.exception(f"Rate limiter failed for tool {tool_name}")

                # call tool
                try:
                    tool_result = await client.call_tool(tool_name, **args)
                    success = True
                except Exception as e:
                    logging.exception(f"Tool '{tool_name}' call failed: {e}")
                    tool_result = {"error": str(e)}
                    success = False
                # auditing
                if auditor:
                    try:
                        auditor({"session_id": session_id, "tool": tool_name, "args": args, "result": tool_result, "success": success})
                    except Exception:
                        logging.exception("Auditor callback failed")
                # append tool result to conversation as a tool role
                try:
                    payload = json.dumps({"tool": tool_name, "result": tool_result})
                except Exception:
                    payload = str(tool_result)
                client.append_message(session_id or "default", "tool", payload, {"tool": tool_name})
                calls += 1
                # re-invoke model once to get updated response; pick provider from last response
                try:
                    provider = response.provider or (next(iter(client.providers.keys())) if client.providers else None)
                    if provider is None:
                        break
                    last_resp = await client.generate(session_id or "default", provider=provider, user_message="", skip_tool_loop=True)
                    continue
                except Exception:
                    logging.exception("Failed to re-invoke model after tool call")
                    break
            break
        return last_resp

    return on_message_end
