# universal_ai_client/auditor.py
import json
from typing import Any, Callable, Dict

class FileAuditor:
    def __init__(self, path: str, redactor: Callable[[Dict[str,Any]], Dict[str,Any]] = None):
        self.path = path
        self.redactor = redactor or (lambda x: x)

    def audit(self, entry: Dict[str, Any]):
        safe = self.redactor(entry)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(safe) + "\n")
