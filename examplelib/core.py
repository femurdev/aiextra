import requests
import json
import time
from typing import Callable, Dict, Any, List, Optional, Union, Deque
from collections import deque
from femur.utils import Color, wakatime_wait
from numpy import random as rand

class OpenAITool:
    def __init__(self, name: str, func: Callable, description: str = "", parameters = None): # , user_value = None
        """
        Initialize a tool for use with OpenAI API.

        Args:
            name: The name of the tool
            func: The function to call when the tool is invoked
            description: A description of what the tool does
            parameters: JSONSchema object describing the parameters
        """
        self.name = name
        self.func = func
        self.description = description or func.__doc__ or ""
        self.parameters = parameters or {
            "type": "object",
            "properties": {},
            "required": []
        }
        # self.user_value = user_value

    def to_dict(self) -> Dict[str, Any]:
        """Convert the tool to a dictionary format expected by OpenAI API."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def call(self, **kwargs):
        """Call the tool's function with the provided arguments."""
        try:
            return self.func(**kwargs), kwargs
        except Exception as e:
            return str(e), kwargs


class OpenAIWrapper:
    def __init__(self, api_key: str = "", base_url: str = "https://api.openai.com/v1",
                 rate_limit: int = 5, rate_limit_period: int = 60):
        """
        Initialize the OpenAI API wrapper.

        Args:
            api_key: The API key for authentication
            base_url: The base URL for the API
            rate_limit: Maximum number of API calls allowed per rate_limit_period
            rate_limit_period: Time period in seconds for the rate limit (default: 60s)
        """
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.tools: Dict[str, OpenAITool] = {}
        self.project_directory: str = ""
        self.context: Dict[str, Any] = {}

        # Rate limiting
        self.rate_limit = rate_limit
        self.rate_limit_period = rate_limit_period
        self.request_timestamps: Deque[float] = deque(maxlen=rate_limit)

        # Debug settings
        self.debug = False

    def set_api_key(self, api_key: str):
        """Set the API key for authentication."""
        self.api_key = api_key

    def set_base_url(self, base_url: str):
        """Set the base URL for the API."""
        self.base_url = base_url.rstrip("/")

    def set_project_directory(self, project_directory: str):
        """Set the project directory for context."""
        self.project_directory = project_directory

    def register_tool(self, tool: OpenAITool):
        """Register an OpenAITool object."""
        self.tools[tool.name] = tool

    def register_tools(self, tools: List[OpenAITool]):
        """Register multiple OpenAITool objects at once."""
        for tool in tools:
            self.register_tool(tool)

    def set_debug(self, debug: bool):
        """Enable or disable debug mode."""
        self.debug = debug

    def _check_rate_limit(self, wait: bool = True) -> bool:
        """
        Check if we've exceeded the rate limit.

        Args:
            wait: If True, wait until we can make another request
                 If False, return immediately with a boolean indicating if we can proceed

        Returns:
            True if we can proceed with the request, False otherwise
        """
        now = time.time()

        # Remove expired timestamps
        while self.request_timestamps and now - self.request_timestamps[0] > self.rate_limit_period:
            self.request_timestamps.popleft()

        # Check if we've hit the rate limit
        if len(self.request_timestamps) >= self.rate_limit:
            if not wait:
                return False

            # Calculate time to wait
            oldest_timestamp = self.request_timestamps[0]
            wait_time = self.rate_limit_period - (now - oldest_timestamp) + 0.1  # Add small buffer

            if self.debug:
                print(f"Rate limit reached. Waiting {wait_time:.1f} seconds...")

            # Wait until we can make another request
            time.sleep(wait_time)

            # Recursive check after waiting to ensure we can proceed
            return self._check_rate_limit(wait)

        return True

    def _post(self, endpoint: str, payload: Dict[str, Any],
              respect_rate_limit: bool = True, wait_for_rate_limit: bool = True, retry = 0) -> Dict[str, Any]:
        """
        Send a POST request to the API.

        Args:
            endpoint: API endpoint to call
            payload: Request payload
            respect_rate_limit: Whether to respect rate limits
            wait_for_rate_limit: If True, wait when rate limited; if False, raise exception

        Returns:
            API response as dictionary

        Raises:
            RateLimitException: If rate limited and wait_for_rate_limit is False
            requests.exceptions.HTTPError: For other API errors
        """
        # Check rate limit
        if respect_rate_limit:
            can_proceed = self._check_rate_limit(wait=wait_for_rate_limit)
            if not can_proceed:
                raise RateLimitException(
                    f"Rate limit of {self.rate_limit} requests per {self.rate_limit_period} seconds exceeded.")

        # Make the request
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        response = requests.post(f"{self.base_url}/{endpoint}", headers=headers, json=payload)
        if str(response.status_code).startswith("2"):
            if respect_rate_limit:
                self.request_timestamps.append(time.time())
            return response.json()
        else:
            if retry > 2:
                print(f"{Color.YELLOW.value}Taking a break...{Color.RESET.value}")
                wakatime_wait(abs(rand.normal(loc=60*15, scale=60*5)))
            if retry > 5:
                print("Failed 5 times")
                print(headers)
                print(payload)
                response.raise_for_status()
            print(f"Error, retrying {retry+1}")
            #
            try:
                response.raise_for_status()
            except Exception as e:
                print(e)
            return self._post(endpoint, payload, respect_rate_limit, wait_for_rate_limit, retry+1)

    def complete(self, model: str, messages: list, tools: bool = True,
                 temperature: float = 0.7, stream: bool = False,
                 respect_rate_limit: bool = True, wait_for_rate_limit: bool = True) -> Union[str, List[Dict]]:
        """
        Send a chat completion request. If tools are enabled, handle tool calls.

        Args:
            model: The model to use for completion
            messages: List of message dictionaries
            tools: Whether to include tools in the request
            temperature: Sampling temperature
            stream: Whether to stream the response
            respect_rate_limit: Whether to respect rate limits
            wait_for_rate_limit: If True, wait when rate limited; if False, raise exception

        Returns:
            Either the model's content response or a list of tool results
        """
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }

        returnValue = []

        if tools and self.tools:
            payload["tools"] = [tool.to_dict() for tool in self.tools.values()]


        if stream:
            return self._stream_complete(payload, endpoint="chat/completions",
                                        respect_rate_limit=respect_rate_limit,
                                        wait_for_rate_limit=wait_for_rate_limit)

        response = self._post("chat/completions", payload,
                             respect_rate_limit=respect_rate_limit,
                             wait_for_rate_limit=wait_for_rate_limit)
        choice = response["choices"][0]["message"]

        if "tool_calls" in choice:
            results = []
            for call in choice["tool_calls"]:
                name = call["function"]["name"]
                args = json.loads(call["function"].get("arguments", "{}"))
                if name in self.tools:
                    result = self.tools[name].call(**args)
                    results.append({"tool": name, "result": result})
                    returnValue.append({
                        "obj": self.tools[name],
                        "args": args,
                        "result": result
                    })

                    # Add tool response to messages
                    messages.append({
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [call]
                    })

                    messages.append({
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "name": name,
                        "content": str(result)
                    })
            return returnValue

        return choice.get("content", "")

    def _stream_complete(self, payload: Dict[str, Any], endpoint: str = "chat/completions",
                        respect_rate_limit: bool = True, wait_for_rate_limit: bool = True):
        """Stream completion response. Not implemented in this version."""
        raise NotImplementedError("Streaming is not implemented in this version")

    def update_context(self, key: str, value: Any):
        """Update the context with a key-value pair."""
        self.context[key] = value

    def get_context(self, key: str, default: Any = None) -> Any:
        """Get a value from the context."""
        return self.context.get(key, default)


class RateLimitException(Exception):
    """Exception raised when rate limit is exceeded."""
    pass
