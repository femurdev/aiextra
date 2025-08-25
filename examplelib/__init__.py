"""
FEMUR: Function Execution with Models Using Requests

A package for integrating AI models with function calling capabilities.
"""

from .core import OpenAITool, OpenAIWrapper
from .tools import register_builtin_tools

__version__ = "0.1.0"
__all__ = ["OpenAITool", "OpenAIWrapper", "register_builtin_tools"]
