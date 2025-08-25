# universal_ai_client/cache.py
import time
class SimpleCache:
    def __init__(self):
        self.store = {}
    def set(self, key, value, ttl=60):
        self.store[key] = (value, time.time() + ttl)
    def get(self, key):
        val = self.store.get(key)
        if not val:
            return None
        payload, exp = val
        if time.time() > exp:
            del self.store[key]
            return None
        return payload
