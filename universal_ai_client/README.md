Universal AI Client
====================

A lightweight, pluggable Python client that exposes a single, consistent API for interacting with multiple LLM providers (OpenAI, Claude, and local open-source models). It supports both streaming (token-by-token) and all-in-one responses, automatic JSON-schema tool registration and sandboxed tool execution, conversation/session management, retries/backoff, caching, and middleware hooks.

Quick highlights
- Pluggable backends: OpenAI, Claude (illustrative), Transformers (local) adapters.
- Streaming + all-in-one responses with normalized StreamToken/Response types.
- Tool registry with JSON-schema registration and subprocess sandboxing (JSON stdin/stdout protocol).
- Conversation/session management (stateless + managed).
- Provider-aware error classification and retry_with_backoff.
- Auditing (FileAuditor, RedisAuditor) and middleware hooks (on_message_start/on_token/on_message_end/on_tool_call_*).

Getting started
---------------
1) Create a venv and install test deps:

   python3 -m venv venv && source venv/bin/activate
   python3 -m pip install --upgrade pip
   pip install pytest pytest-asyncio

2) Optional (integration): install provider SDKs

   pip install openai transformers torch redis jsonschema anthropic

3) Run the examples (mock backends included):

   cd universal_ai_client
   python3 examples.py

Quick usage snippets
--------------------
Create client and register providers:

from universal_ai_client import UniversalClient, ProviderConfig
from universal_ai_client.backends_openai import OpenAIBackend
from universal_ai_client.backends_transformers import TransformersBackend

providers = [
    ProviderConfig("openai", OpenAIBackend(api_key="sk-..."), default_model="gpt-4"),
    ProviderConfig("local", TransformersBackend(model_name="gpt2"), default_model="gpt2"),
]
client = UniversalClient(providers=providers)

All-in-one generation (stateless):

resp = await client.generate(session_id="sess1", provider="openai", user_message="Summarize X", stateless=True)
print(resp.text)

Streaming (token-by-token):

async def on_token_hook(token):
    print(token.token, end="", flush=True)

client.middleware.add_hook("on_token", on_token_hook)
await client.generate("sess1", provider="openai", user_message="Stream this please", stream=True)

Tool registration (sandboxed subprocess):

client.register_tool({"name":"run_script","description":"Run sandboxed script","parameters":{}})
client.tool_registry.get("run_script").bind_subprocess(["/usr/bin/python3","/path/to/sandboxed_tool.py"], timeout=2.0)

Running tests
-------------
- Unit tests are written with pytest + pytest-asyncio. Run them from the project root:

  cd universal_ai_client
  pytest -q

Docs & architecture
-------------------
See ARCHITECTURE.md for a high-level architecture overview and guidance for adding new backends, middleware, and tools.

Contributing
------------
- Add a provider adapter by implementing the BaseBackend interface (generate + stream) and normalizing outputs to Response/StreamToken.
- Keep integration tests for heavy dependencies in a separate CI job.

License
-------
MIT (example)
