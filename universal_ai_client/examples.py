"""Usage examples for the Universal AI Client"""
import asyncio
from universal_ai_client import UniversalClient, ProviderConfig
from universal_ai_client import backends


async def main():
    providers = [
        ProviderConfig(name="openai", backend=backends.MockOpenAIBackend(), default_model="gpt-4"),
        ProviderConfig(name="claude", backend=backends.MockClaudeBackend(), default_model="claude-v1"),
        ProviderConfig(name="local", backend=backends.LocalModelBackend(), default_model="local-v1"),
    ]

    client = UniversalClient(providers=providers)

    # register a tool
    client.register_tool({"name": "get_time", "description": "returns current time", "parameters": {}})

    # add middleware hooks
    async def on_start(session_id, provider, messages):
        print(f"START: session={session_id}, provider={provider}")

    async def on_token(token):
        print(token.token, end="")

    async def on_end(response=None, error=None):
        print("\nEND:", response.text if response else error)

    client.middleware.add_hook("on_message_start", on_start)
    client.middleware.add_hook("on_token", on_token)
    client.middleware.add_hook("on_message_end", on_end)

    # conversation mode
    session_id = "sess1"
    res = await client.generate(session_id, provider="openai", user_message="Hello from user", stream=False)
    print("OpenAI response:", res.text)

    # streaming from Claude
    res2 = await client.generate(session_id, provider="claude", user_message="Stream this please", stream=True)
    print("Claude final:", res2.text)

    # stateless call to local
    res3 = await client.generate(session_id, provider="local", user_message="Stateless ping", stateless=True)
    print("Local:", res3.text)


if __name__ == "__main__":
    asyncio.run(main())
