Universal AI Client — Architecture

Overview

The Universal AI Client is a Python library that provides a single, consistent interface to multiple LLM backends (OpenAI, Claude, and local open-source models). It standardizes streaming and all-in-one responses, supports tool registration and safe execution, provides middleware hooks, caching, retry/backoff, and multi-model orchestration.

Goals
- Pluggable backends: add providers with minimal boilerplate.
- Unified response semantics: streaming (token-by-token) and all-in-one responses via Response and StreamToken models.
- Safe tool execution: JSON-schema tool registration, per-tool whitelisting, timeouts, subprocess sandboxing and auditing.
- Reliability: retries, exponential backoff, provider fallbacks, and normalized error handling.
- Extensibility: middleware hooks for logging, moderation, redaction, and custom business logic.

High-level Components

1. Core
- universal_ai_client.core.UniversalClient
  - Manages providers, conversations (session history), tool registry, middleware, and cache.
  - Public methods: generate (async + sync wrapper), generate_with_tool_loop, call_tool, register_tool, reset_conversation.
- Models
  - Message: role/content/metadata
  - Response: text/raw/provider/finish_reason
  - StreamToken: token/index/provider

2. Backends (Provider Adapters)
- BaseBackend Protocol: each backend must implement generate(...) and stream(...).
- Provided adapters:
  - Mock backends (for tests/examples).
  - OpenAI adapter: prefers async SDK (ChatCompletion.acreate stream) and falls back to sync executor. Normalizes streaming deltas to StreamToken.
  - Claude adapter: illustrative Anthropic wrapper.
  - Transformers adapter: local model adapter using HF pipeline and TextIteratorStreamer (when available) or chunked fallback.

How to add a provider
1. Implement an adapter class conforming to BaseBackend with:
   - async generate(messages: List[Message], **kwargs) -> Response
   - async stream(messages: List[Message], on_token: Callable[[StreamToken], None], **kwargs)
2. Create ProviderConfig(name, backend_instance, api_key=None, default_model=None)
3. Add to UniversalClient(providers=[...])

Notes
- Backends should normalize their outputs to Response and emit StreamToken instances during streaming.
- Streaming should be cancellable and bounded (max_stream_tokens, total_timeout) to prevent runaway costs.

3. Tools & Tool Registry
- Tool.from_json parses a simple JSON schema and constructs a Tool object.
- ToolRegistry: register, list, get, call.
- Tool supports: bind(func), bind_subprocess(cmd, timeout) — subprocess uses JSON on stdin and expects JSON on stdout.
- Validation: optional jsonschema validation for tool parameters.
- Call-time protections: client.call_tool(tool_name, timeout=secs) enforces per-tool timeouts and runs sync tool functions in a thread executor to avoid blocking the loop.

4. Tool Auto-invocation & Middleware
- generate_with_tool_loop inspects model outputs for JSON tool-request objects: {"tool": "name", "args": {...}}.
- make_tool_invocation_middleware provides middleware to automatically call tools when model emits a tool request; middleware supports:
  - allowed_tools whitelist
  - per-tool rate-limits (AsyncRateLimiter)
  - auditing hook (FileAuditor/RedisAuditor)
  - loop limit (max_tool_calls) to prevent DoS

- MiddlewareManager allows registering async hooks for:
  - on_message_start(session_id, provider, messages)
  - on_token(token)
  - on_message_end(response, error=None)
  - on_tool_call_start(tool_name, args)
  - on_tool_call_end(tool_name, result/error)

5. Cache
- SimpleCache (in-memory) and RedisCache (optional) implementations.
- Cache key generated from provider/model/user_message and the conversation history (SHA256 hash) to avoid collisions.
- Cache stores serializable Response data (text/provider/finish_reason); raw provider SDK objects are not stored.

6. Reliability
- retry_with_backoff helper (async) provides retries with exponential backoff.
- normalize_error standardizes exception types into {type, message, transient, code}.
- Provider-specific error mapping is used to decide whether errors are transient and worth retrying.
- Orchestrator: send the same request to multiple providers and merge results (strategies: longest, majority, arbiter).

7. Auditing & Sandbox
- Auditors: FileAuditor (append-only JSON lines) and RedisAuditor (rpush) provided.
- Tool subprocess sandbox:
  - Tool.bind_subprocess(cmd, timeout) exposes a simple JSON stdin/stdout contract.
  - Example preexec_fn with resource.setrlimit (rlimit) for CPU/memory/file limits is provided as a helper for production sandboxing.
  - For strong isolation use containerization (Docker) or syscall filtering (seccomp) in production.

8. Rate Limiting & Backpressure
- AsyncRateLimiter implements token-bucket or simple rate-limiting.
- Streaming backpressure: on_token hook can implement flow control by using an asyncio.Queue with bounded size; backend.stream is encouraged to respect consumer delays.

9. Tests & CI
- Unit tests (pytest + pytest-asyncio) mock provider SDKs for streaming and error cases, verify tool-loop behaviors, call_tool timeouts, and audit recording.
- CI scaffold (GitHub Actions) runs unit tests on multiple Python versions; optional integration jobs run heavy-dependency tests with secrets.

Usage Examples (summary)
- Register providers, register a tool, set middleware hooks, call client.generate(session_id, provider="openai", user_message="...") in streaming or all-in-one mode.
- Use client.generate(..., allowed_tools=["toolname"]) to restrict tool usage per call.
- Use Tool.bind_subprocess for sandboxed tools and register FileAuditor via middleware to persist tool invocations.

Design Notes & Best Practices
- Keep provider adapters thin: implement generate/stream and normalize outputs.
- Avoid storing raw provider SDK objects in caches or audits; store serializable metadata only.
- Always enable per-tool timeouts and a whitelist for tool auto-invocation in production.
- Prefer subprocess sandboxing + rlimit for local tools; use containers for strict isolation.
- Use the middleware hooks for cross-cutting concerns (logging, redaction, moderation, metrics).

Roadmap (next items)
- Finalize OpenAI adapter streaming controls and error mapping (in progress).
- Harden subprocess sandboxing and auditing with verification tests.
- Improve local-model token-level streaming (TextIteratorStreamer) and add a tiny HF integration test.
- Add packaging and full CI matrix with optional integration jobs.
