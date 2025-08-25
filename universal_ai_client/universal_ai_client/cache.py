"""Simple in-memory cache with TTL support"""
import time
from typing import Any, Dict, Optional


class SimpleCache:
    def __init__(self, default_ttl: int = 60):
        self.store: Dict[str, Any] = {}
        self.expiry: Dict[str, float] = {}
        self.default_ttl = default_ttl

    def set(self, key: str, value: Any, ttl: Optional[int] = None):
        self.store[key] = value
        self.expiry[key] = time.time() + (ttl if ttl is not None else self.default_ttl)

    def get(self, key: str) -> Optional[Any]:
        if key in self.store:
            if time.time() < self.expiry.get(key, 0):
                return self.store[key]
            else:
                self.delete(key)
        return None

    def delete(self, key: str):
        if key in self.store:
            del self.store[key]
            del self.expiry[key]

    def clear(self):
        self.store.clear()
        self.expiry.clear()
