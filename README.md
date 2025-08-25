Universal AI Client
===================

A unified, pluggable Python client for interacting with multiple LLM backends (OpenAI, Claude/Anthropic, local HF models). This repository is a prototype and scaffold that demonstrates:

- A single async + sync UniversalClient API (generate and stream)
- Pluggable backend adapters following a small contract
- Token-level streaming normalization so token streams reconstruct the full response
- Tool registry with JSON-schema registration and sandboxed subprocess binding
- Middleware hooks (on_message_start, on_token, on_message_end, tool hooks)
- Simple in-memory cache and file-based auditor (redaction hooks)
- Retry-with-backoff utilities and a provider error-normalization sketch
- Orchestrator skeleton for multi-provider fan-out and merge strategies

This prototype is intentionally mock-first so unit tests are fast and do not require external API keys.

Quickstart
----------
1. Create and activate a virtualenv

   python3 -m venv venv && source venv/bin/activate

2. Install test/dev deps

   python3 -m pip install --upgrade pip
   pip install pytest pytest-asyncio

3. Run the example (from repository root)

   python3 examples.py

4. Run unit tests (mock-only)

   cd universal_ai_client
   python3 -m pytest -q

Repository Layout
-----------------
- universal_ai_client/
  - core.py          -> UniversalClient, models, session management
  - token_normalizer.py -> TokenNormalizer to normalize token streams
  - middleware.py    -> Middleware manager and event hooks
  - tools.py         -> ToolRegistry and subprocess sandbox sketch
  - utils.py         -> retry/backoff and error normalization helpers
  - cache.py         -> Simple in-memory cache
  - auditor.py       -> FileAuditor + redaction hook
  - backends_mock.py -> Mock adapters for tests
  - backends_openai.py -> Mock OpenAI adapter demonstrating streaming controls
  - orchestrator.py  -> fan-out / merge skeleton
  - tests/           -> pytest unit tests (mock-only)
- examples.py        -> runnable demo showing streaming + all-in-one usage

Usage Examples
--------------
See examples.py for runnable demos and quick code snippets in README.

- All-in-one call:
  resp = await client.generate(session_id, provider, "Summarize this...", stateless=True)

- Streaming call (token-by-token):
  await client.generate(session_id, provider, "Stream this", stream=True, chunk_size=2, total_timeout=5.0)

- Tool registration and sandboxed subprocess example

  client.register_tool({"name":"run_script","description":"Run sandboxed script","parameters":{"type":"object"}})
  tool = client.tool_registry.get("run_script")
  tool.bind_subprocess(["/usr/bin/python3","examples/tools/run_tool.py"], timeout=2.0)

Testing
-------
- Unit tests are mock-only and local. Run with:

  cd universal_ai_client
  python3 -m pytest -q

Notes & Production Recommendations
----------------------------------
- The provided subprocess RLIMITs are examples and not a substitute for robust isolation. For production, run user-supplied tool code inside ephemeral containers with seccomp + namespaces.
- Use a persistent external cache (Redis) for multi-process deployments.
- Add Prometheus/OpenTelemetry instrumentation via middleware hooks for metrics and traces.

Contributing
------------
Contributions welcome. If you add adapters (OpenAI, Claude, Transformers), please:
- Implement the backend contract (async generate + async stream)
- Normalize streamed output into StreamToken and use TokenNormalizer
- Add contract tests under tests/ for the adapter

License
-------
MIT (prototype)
