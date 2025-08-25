"""Auditor sinks for tool invocation auditing: FileAuditor and RedisAuditor."""
import json
import threading
from typing import Any, Dict, Optional


class FileAuditor:
    def __init__(self, path: str, append: bool = True, encoding: str = "utf-8"):
        self.path = path
        self.lock = threading.Lock()
        self.mode = "a" if append else "w"
        self.encoding = encoding

    def audit(self, entry: Dict[str, Any]):
        line = json.dumps(entry, default=str)
        with self.lock:
            with open(self.path, self.mode, encoding=self.encoding) as f:
                f.write(line + "\n")


class RedisAuditor:
    def __init__(self, redis_url: str = "redis://localhost:6379/0", key: str = "audits"):
        try:
            import redis
        except Exception:
            raise ImportError("redis package is required for RedisAuditor. Install with 'pip install redis'")
        self.client = redis.from_url(redis_url)
        self.key = key

    def audit(self, entry: Dict[str, Any]):
        import pickle
        self.client.rpush(self.key, pickle.dumps(entry))
