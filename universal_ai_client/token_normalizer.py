# universal_ai_client/token_normalizer.py
class TokenNormalizer:
    def __init__(self):
        self.buffer = ""

    def feed(self, fragment: str) -> str:
        # Simple approach: append fragment, but if overlap exists remove overlap.
        if not fragment:
            return ""
        # If buffer suffix overlaps fragment prefix, trim fragment start
        max_overlap = min(len(self.buffer), len(fragment))
        overlap = 0
        for i in range(max_overlap, 0, -1):
            if self.buffer.endswith(fragment[:i]):
                overlap = i
                break
        out = fragment[overlap:]
        self.buffer += out
        return out

    def reset(self):
        self.buffer = ""
