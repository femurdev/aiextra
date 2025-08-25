"""Redis-backed cache implementation (optional)
Requires: redis (pip install redis)
"""
import time
from typing import Any, Optional


class RedisCache:
    def __init__(self, redis_url: str = "redis://localhost:6379/0", default_ttl: int = 60):
        try:
            import redis
        except Exception:
            raise ImportError("redis package is required for RedisCache. Install with 'pip install redis'")
        self.client = redis.from_url(redis_url)
        self.default_ttl = default_ttl

    def set(self, key: str, value: Any, ttl: Optional[int] = None):
        import pickle
        data = pickle.dumps(value)
        self.client.set(key, data, ex=(ttl if ttl is not None else self.default_ttl))

    def get(self, key: str) -> Optional[Any]:
        import pickle
        data = self.client.get(key)
        if not data:
            return None
        try:
            return pickle.loads(data)
        except Exception:
            return None

    def delete(self, key: str):
        self.client.delete(key)

    def clear(self):
        # careful: flushdb is destructive
        self.client.flushdb()
