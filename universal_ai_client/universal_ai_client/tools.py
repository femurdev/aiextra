"""Tool registration and invocation with schema validation, implementation binding and subprocess wrappers"""
from typing import Any, Callable, Dict, List, Optional
import json
import subprocess
import inspect

try:
    import jsonschema
except Exception:
    jsonschema = None


class Tool:
    def __init__(self, name: str, description: str, parameters: Dict[str, Any], func: Optional[Callable] = None):
        self.name = name
        self.description = description
        self.parameters = parameters or {}
        self.func = func
        # optional subprocess configuration
        self._subprocess_cmd: Optional[List[str]] = None
        self._subprocess_timeout: Optional[float] = None

    @staticmethod
    def from_json(js: Dict[str, Any]) -> "Tool":
        # basic validation
        if "name" not in js:
            raise ValueError("Tool JSON must include 'name'")
        return Tool(name=js["name"], description=js.get("description", ""), parameters=js.get("parameters", {}))

    def bind(self, func: Callable[..., Any]):
        self.func = func

    def bind_subprocess(self, cmd: List[str], timeout: Optional[float] = 10.0):
        """Bind a subprocess command as the tool implementation. The tool will send kwargs as JSON to stdin
        and expect JSON on stdout as the result. The subprocess will be run with the provided timeout (seconds).
        """
        self._subprocess_cmd = cmd
        self._subprocess_timeout = timeout

        def _wrapper(**kwargs):
            # run subprocess with JSON on stdin
            inp = json.dumps(kwargs).encode("utf-8")
            try:
                proc = subprocess.run(cmd, input=inp, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=self._subprocess_timeout)
            except subprocess.TimeoutExpired as e:
                raise TimeoutError(f"Tool subprocess timed out: {e}")
            if proc.returncode != 0:
                raise RuntimeError(f"Tool subprocess failed: {proc.stderr.decode('utf-8', errors='ignore')}")
            out = proc.stdout.decode('utf-8')
            try:
                return json.loads(out)
            except Exception:
                # return raw output if not JSON
                return out

        self.func = _wrapper

    def validate(self, kwargs: Dict[str, Any]):
        # Use JSON Schema if provided
        schema = None
        params = self.parameters or {}
        if isinstance(params, dict) and params.get("schema"):
            schema = params.get("schema")
        # fallback: simple required check
        required = params.get("required", []) if isinstance(params, dict) else []

        if schema and jsonschema is not None:
            try:
                jsonschema.validate(instance=kwargs, schema=schema)
            except Exception as e:
                raise ValueError(f"Tool parameter validation failed: {e}")
        else:
            for r in required:
                if r not in kwargs:
                    raise ValueError(f"Missing required parameter '{r}' for tool '{self.name}'")

    def call(self, **kwargs):
        self.validate(kwargs)
        if not self.func:
            raise RuntimeError("Tool has no implementation")
        return self.func(**kwargs)


class ToolRegistry:
    def __init__(self):
        self.tools: Dict[str, Tool] = {}

    def register(self, tool: Tool):
        self.tools[tool.name] = tool

    def list_tools(self) -> List[str]:
        return list(self.tools.keys())

    def get(self, name: str) -> Tool:
        if name not in self.tools:
            raise KeyError(f"Tool '{name}' not registered")
        return self.tools[name]

    def call(self, name: str, **kwargs):
        tool = self.get(name)
        return tool.call(**kwargs)
