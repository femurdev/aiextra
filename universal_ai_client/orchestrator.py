# universal_ai_client/orchestrator.py
import asyncio
from typing import List
from .core import ProviderConfig, Response

async def fan_out_and_pick(providers: List[ProviderConfig], messages, preference="first"):
    # naive: call providers in parallel and return first success or longest text
    async def call_provider(cfg: ProviderConfig):
        return await cfg.backend.generate(messages, model=cfg.default_model)
    tasks = [call_provider(p) for p in providers]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    successes = [r for r in results if isinstance(r, Response)]
    if not successes:
        # bubble up first exception
        for r in results:
            if isinstance(r, Exception):
                raise r
    if preference == "longest":
        return max(successes, key=lambda r: len(r.text))
    return successes[0]
