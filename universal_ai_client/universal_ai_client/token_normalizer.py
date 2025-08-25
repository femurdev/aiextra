"""Token normalization utilities for streaming outputs.

Provides a small stateful TokenNormalizer that helps dedupe overlapping fragments and
preserve sensible whitespace behavior between fragments emitted by different providers.

This is intentionally conservative and heuristic-based: it tries to remove obvious
overlap (e.g., "Hel" followed by "ello" -> emit only "lo") and avoid duplicating
characters when fragments repeat.
"""
from typing import Optional


class TokenNormalizer:
    def __init__(self):
        # complete text emitted so far
        self._last = ""

    def reset(self):
        self._last = ""

    def normalize(self, fragment: str) -> Optional[str]:
        """Return a normalized fragment to append (may be empty string -> returns None).

        Behavior:
        - If fragment is empty or None -> return None
        - Remove the longest prefix of fragment that overlaps with the suffix of the
          already-emitted text to avoid duplication.
        - Do not insert or remove whitespace except to avoid duplicating characters.

        This is a heuristic designed to work for common streaming delta shapes.
        """
        if not fragment:
            return None

        # Fast path: if last is empty, just return fragment
        if not self._last:
            self._last += fragment
            return fragment

        # Find the largest k (<= len(fragment)) such that last.endswith(fragment[:k])
        # Start from the full fragment length down to 1.
        max_k = 0
        max_search = min(len(fragment), len(self._last))
        for k in range(max_search, 0, -1):
            if self._last.endswith(fragment[:k]):
                max_k = k
                break

        result = fragment[max_k:]
        if not result:
            # Nothing new to emit
            return None

        # Update last and return result
        self._last += result
        return result

    def last_text(self) -> str:
        return self._last
