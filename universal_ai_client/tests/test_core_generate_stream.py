# universal_ai_client/tests/test_core_generate_stream.py
import asyncio
from universal_ai_client.core import UniversalClient, ProviderConfig
from universal_ai_client.backends_mock import MockLocalBackend

def test_streaming_reconstructs_full_text():
    async def run():
        providers = [ProviderConfig("local", MockLocalBackend(), default_model="m1")]
        client = UniversalClient(providers=providers)
        # capture tokens
        collected = []
        async def on_token(tok):
            collected.append(tok.token)
        client.middleware.add_hook("on_token", on_token)
        resp = await client.generate("s1", "local", "ignored", stream=True)
        assert "".join(collected).startswith("LOCAL")
    asyncio.get_event_loop().run_until_complete(run())
