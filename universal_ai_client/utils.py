# universal_ai_client/utils.py
import asyncio
import random
from typing import Callable, Any

def async_retry_with_backoff(max_retries=3, initial_delay=0.5, backoff=2.0, jitter=0.1):
    def deco(fn: Callable):
        async def wrapper(*args, **kwargs):
            delay = initial_delay
            for attempt in range(max_retries + 1):
                try:
                    return await fn(*args, **kwargs)
                except Exception as e:
                    is_last = attempt == max_retries
                    if is_last:
                        raise
                    await asyncio.sleep(delay + random.random() * jitter)
                    delay *= backoff
        return wrapper
    return deco

def normalize_error(provider: str, exc: Exception) -> dict:
    # Minimal example: decide if an error is transient
    transient = isinstance(exc, (TimeoutError, ConnectionError))
    return {"provider": provider, "message": str(exc), "transient": transient}
