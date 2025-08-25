# universal_ai_client/middleware.py
import asyncio
from typing import Any, Callable, Dict

class MiddlewareManager:
    def __init__(self):
        self.hooks = {
            "on_message_start": [],
            "on_token": [],
            "on_message_end": [],
            "on_tool_call_start": [],
            "on_tool_call_end": [],
        }

    def add_hook(self, hook_name: str, func: Callable):
        if hook_name not in self.hooks:
            raise ValueError(f"Unknown hook: {hook_name}")
        self.hooks[hook_name].append(func)

    async def _call_hook(self, fn: Callable, *args, **kwargs):
        try:
            if asyncio.iscoroutinefunction(fn):
                await fn(*args, **kwargs)
            else:
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, lambda: fn(*args, **kwargs))
        except TypeError as e:
            # Attempt fallback calling conventions for common hook shapes
            try:
                # prefer token, response, message keys if present
                if 'token' in kwargs:
                    val = kwargs['token']
                    if asyncio.iscoroutinefunction(fn):
                        await fn(val)
                    else:
                        loop = asyncio.get_event_loop()
                        await loop.run_in_executor(None, lambda: fn(val))
                    return
                if 'response' in kwargs:
                    val = kwargs['response']
                    if asyncio.iscoroutinefunction(fn):
                        await fn(val)
                    else:
                        loop = asyncio.get_event_loop()
                        await loop.run_in_executor(None, lambda: fn(val))
                    return
                if len(args) > 0:
                    val = args[0]
                    if asyncio.iscoroutinefunction(fn):
                        await fn(val)
                    else:
                        loop = asyncio.get_event_loop()
                        await loop.run_in_executor(None, lambda: fn(val))
                    return
            except Exception:
                print(f"Middleware hook fallback call failed: {e}")
                return
            # If we couldn't adapt, re-raise the original TypeError
            raise
        except Exception as e:
            # For safety, middleware exceptions are logged but do not stop main flow
            print(f"Middleware hook failed: {e}")

    async def run_hook(self, hook_name: str, *args, **kwargs):
        for fn in list(self.hooks.get(hook_name, [])):
            await self._call_hook(fn, *args, **kwargs)
