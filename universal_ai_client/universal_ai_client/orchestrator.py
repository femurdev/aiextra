"""Multi-model orchestration: fan-out requests, merge/vote responses"""
from typing import List, Dict, Callable, Any
import asyncio

from .core import UniversalClient, ProviderConfig, Response


class Orchestrator:
    def __init__(self, client: UniversalClient):
        self.client = client

    async def gather(self, session_id: str, providers: List[str], user_message: str, **kwargs) -> List[Response]:
        tasks = []
        for p in providers:
            tasks.append(self.client.generate(session_id, provider=p, user_message=user_message, **kwargs))
        results = await asyncio.gather(*tasks, return_exceptions=True)
        responses: List[Response] = []
        for r in results:
            if isinstance(r, Exception):
                responses.append(Response(text="", raw={"error": str(r)}, provider=None))
            else:
                responses.append(r)
        return responses

    def majority_vote(self, responses: List[Response]) -> Response:
        # naive: choose the longest non-empty response text
        best = max(responses, key=lambda r: len(r.text) if r and r.text else 0)
        return best
