import asyncio
import time
import random
from typing import Callable, Any, Optional


class RetryError(Exception):
    pass


async def retry_with_backoff(func: Callable[[], Any], retries: int = 3, initial_delay: float = 0.5, max_delay: float = 5.0):
    attempt = 0
    while True:
        try:
            return await func()
        except Exception as e:
            attempt += 1
            if attempt > retries:
                raise RetryError(str(e))
            delay = min(max_delay, initial_delay * (2 ** (attempt - 1)) * (1 + random.random()))
            await asyncio.sleep(delay)


def _match_exception_name(e: Exception, names: list) -> bool:
    try:
        return e.__class__.__name__ in names
    except Exception:
        return False


def normalize_error(e: Exception, provider: Optional[str] = None) -> dict:
    """Normalize exceptions into a structured dict with a simple classification.
    Fields: type, message, transient (bool), code (optional).

    Optionally accepts provider to enable provider-specific mappings (OpenAI, Anthropic, etc.).
    """
    etype = type(e).__name__
    msg = str(e)
    transient = False
    code = None

    # provider-specific mappings based on exception class names (avoid hard dependency)
    if provider:
        p = provider.lower()
        # OpenAI mappings
        if p == "openai":
            # class names commonly used in openai SDK
            if _match_exception_name(e, ["RateLimitError", "APIError", "ServiceUnavailableError", "RetryError"]):
                transient = True
            if _match_exception_name(e, ["AuthenticationError", "InvalidRequestError", "PermissionError"]):
                transient = False
        # Anthropic / Claude-like mappings (heuristic)
        elif p == "anthropic" or p == "claude":
            if _match_exception_name(e, ["RateLimitError", "ServiceError", "APIConnectionError"]):
                transient = True
            if _match_exception_name(e, ["AuthenticationError", "InvalidRequestError"]):
                transient = False

    # fallback heuristics
    if not provider:
        transient_exceptions = (RetryError, asyncio.TimeoutError, TimeoutError)
        network_indicators = ("connection", "timeout", "timed out", "tempor")

        if isinstance(e, transient_exceptions):
            transient = True
        else:
            low = msg.lower()
            if any(k in low for k in network_indicators):
                transient = True

    # extract code if present on exception
    code = getattr(e, 'code', None) or getattr(e, 'status_code', None)

    return {"type": etype, "message": msg, "transient": bool(transient), "code": code}
