# examples.py
import asyncio
from universal_ai_client.core import UniversalClient, ProviderConfig
from universal_ai_client.backends_mock import MockOpenAIBackend, MockLocalBackend

async def main():
    providers = [
        ProviderConfig("openai", MockOpenAIBackend(), default_model="gpt-mock"),
        ProviderConfig("local", MockLocalBackend(), default_model="gpt2"),
    ]
    client = UniversalClient(providers=providers)

    # Add a simple token hook
    async def on_token(tok):
        print(tok.token, end="")
    client.middleware.add_hook("on_token", on_token)

    # Streaming call (local)
    print("Streaming from local:")
    await client.generate("sess1", "local", "stream this please", stream=True)

    # All-in-one call (openai)
    resp = await client.generate("sess1", "openai", "Please reverse this", stateless=True)
    print("\nAll-in-one openai:", resp.text)

if __name__ == "__main__":
    asyncio.run(main())
