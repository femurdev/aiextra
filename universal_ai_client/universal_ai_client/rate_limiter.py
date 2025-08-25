"""Simple async rate limiter with queueing (token bucket-like)"""
import asyncio
import time
from typing import Optional


class AsyncRateLimiter:
    def __init__(self, rate: float = 1.0, capacity: Optional[int] = None):
        """rate: tokens per second"""
        self.rate = rate
        self.capacity = capacity or max(1, int(rate))
        self.tokens = self.capacity
        self.last = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self):
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self.last
            self.last = now
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            if self.tokens >= 1:
                self.tokens -= 1
                return
            # need to wait
            needed = (1 - self.tokens) / self.rate
        await asyncio.sleep(needed)
        async with self._lock:
            self.tokens = max(0, self.tokens - 1)

    async def __aenter__(self):
        await self.acquire()

    async def __aexit__(self, exc_type, exc, tb):
        return False
