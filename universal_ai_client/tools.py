import asyncio
import json
import subprocess
import resource
from typing import Any, Callable, Dict, Optional

class Tool:
    def __init__(self, schema: Dict[str, Any]):
        self.schema = schema
        self._callable = None
        self._subprocess_cmd = None
        self._subprocess_timeout = None

    def bind(self, func: Callable):
        self._callable = func

    def bind_subprocess(self, cmd: list, timeout: float = 2.0):
        self._subprocess_cmd = cmd
        self._subprocess_timeout = timeout

    async def call(self, args: Optional[Dict[str, Any]] = None):
        # Determine timeout: prefer schema timeout, then bound subprocess timeout, else default
        default_timeout = float(self.schema.get("timeout", 5.0)) if isinstance(self.schema, dict) else 5.0
        timeout = default_timeout
        if self._subprocess_cmd and self._subprocess_timeout:
            timeout = self._subprocess_timeout

        if self._callable:
            loop = asyncio.get_event_loop()
            # Run callable in executor and enforce timeout so it cannot block the event loop indefinitely
            fut = loop.run_in_executor(None, lambda: self._callable(args))
            try:
                return await asyncio.wait_for(fut, timeout=timeout)
            except asyncio.TimeoutError:
                raise TimeoutError("Tool callable timed out")
        elif self._subprocess_cmd:
            # Subprocess path handles its own timeout, but keep an outer guard as well
            try:
                return await asyncio.wait_for(self._call_subprocess_json(self._subprocess_cmd, args, self._subprocess_timeout), timeout=timeout + 1.0)
            except asyncio.TimeoutError:
                raise TimeoutError("Tool subprocess timed out")
        else:
            raise RuntimeError("Tool not bound")

    async def _call_subprocess_json(self, cmd, args, timeout):
        def preexec():
            # conservative rlimits (example)
            try:
                resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
                resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
                resource.setrlimit(resource.RLIMIT_FSIZE, (4 * 1024 * 1024, 4 * 1024 * 1024))
            except Exception:
                pass

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, preexec_fn=preexec)
        input_data = json.dumps(args or {})
        loop = asyncio.get_event_loop()
        try:
            # Run communicate in threadpool and enforce timeout via subprocess.communicate's timeout parameter
            def communicate():
                try:
                    out, err = proc.communicate(input_data, timeout=timeout)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    raise
                return out, err

            out, err = await loop.run_in_executor(None, communicate)

            if proc.returncode != 0:
                # Truncate stderr for safety in error messages
                serr = (err or "").strip()
                if len(serr) > 1000:
                    serr = serr[:1000] + "... (truncated)"
                raise RuntimeError(f"Tool process exit {proc.returncode}: {serr}")

            # Truncate large stdout before parsing
            out = out or ""
            max_out = 2_000_000  # 2MB
            if len(out) > max_out:
                out = out[:max_out] + "\n... (truncated)"

            try:
                return json.loads(out)
            except Exception as e:
                # If JSON decode fails, include a truncated snippet to help debugging
                snippet = out[:1000]
                raise RuntimeError(f"Tool subprocess returned invalid JSON: {e}; output snippet: {snippet}")

        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except Exception:
                pass
            raise TimeoutError("Tool subprocess timed out")
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
            raise

class ToolRegistry:
    def __init__(self):
        self.tools: Dict[str, Tool] = {}

    def register(self, schema: Dict[str, Any]):
        name = schema["name"]
        self.tools[name] = Tool(schema)

    def get(self, name: str) -> Tool:
        return self.tools[name]
