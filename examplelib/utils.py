import os
import json
import time
from enum import Enum
from typing import Dict, Any, List, Optional
import random

class Color(Enum):
    """ANSI color codes for terminal output."""
    RESET = "\033[0m"
    BLACK = "\033[30m"
    BLACKBG = "\033[40m"
    RED = "\033[31m"
    REDBG = "\033[41m"
    GREEN = "\033[32m"
    GREENBG = "\033[42m"
    YELLOW = "\033[33m"
    YELLOWBG = "\033[43m"
    BLUE = "\033[34m"
    BLUEBG = "\033[44m"
    MAGENTA = "\033[35m"
    MAGENTABG = "\033[45m"
    CYAN = "\033[36m"
    CYANBG = "\033[46m"
    WHITE = "\033[37m"
    WHITEBG = "\033[47m"


def print_colored(text: str, color: Color) -> None:
    """Print colored text to the terminal."""
    print(f"{color.value}{text}{Color.RESET.value}")


def load_context(context_file: str) -> Dict[str, Any]:
    """Load context from a JSON file."""
    if not os.path.exists(context_file):
        return {}

    try:
        with open(context_file, 'r') as file:
            return json.load(file)
    except Exception:
        return {}


def save_context(context_file: str, context: Dict[str, Any]) -> None:
    """Save context to a JSON file."""
    try:
        with open(context_file, 'w') as file:
            json.dump(context, file, indent=4)
    except Exception as e:
        print_colored(f"Error saving context: {str(e)}", Color.RED)


def format_messages_for_display(messages: List[Dict[str, Any]]) -> str:
    """Format messages for display in the terminal."""
    output = []
    for message in messages:
        role = message.get("role", "unknown")
        content = message.get("content", "")

        if role == "system":
            output.append(f"{Color.YELLOW.value}[System]{Color.RESET.value} {content}")
        elif role == "user":
            output.append(f"{Color.GREEN.value}[User]{Color.RESET.value} {content}")
        elif role == "assistant":
            output.append(f"{Color.BLUE.value}[Assistant]{Color.RESET.value} {content}")
        elif role == "tool":
            name = message.get("name", "unknown_tool")
            output.append(f"{Color.MAGENTA.value}[Tool: {name}]{Color.RESET.value} {content}")
        else:
            output.append(f"{Color.WHITE.value}[{role}]{Color.RESET.value} {content}")

    return "\n\n".join(output)


def create_directory_if_not_exists(directory: str) -> None:
    """Create a directory if it does not exist."""
    if not os.path.exists(directory):
        os.makedirs(directory)


def generate_timestamp() -> str:
    """Generate a timestamp string."""
    return time.strftime("%Y-%m-%d_%H-%M-%S")

def select_from_list(options: List[str], prompt: str = "Select an option:") -> Optional[str]:
    """Prompt the user to select an option from a list."""
    if not options:
        print_colored("No options available to select from.", Color.RED)
        return None

    print_colored(prompt, Color.CYAN)
    for idx, option in enumerate(options, start=1):
        print(f"{Color.YELLOW.value}{idx}. {option}{Color.RESET.value}")

    while True:
        choice = input(f"{Color.GREEN.value}Enter choice (1-{len(options)}): {Color.RESET.value}")
        if choice.isdigit():
            index = int(choice) - 1
            if 0 <= index < len(options):
                return options[index]
        print_colored("Invalid choice. Please try again.", Color.RED)

def wakatime_wait(timeToSleep):
    end = time.time() + timeToSleep
    while time.time() < end:
        print(f"{Color.YELLOW.value}Sleeping for {round(end-time.time(), 2):6.2f} / {round(timeToSleep,2):6.2f} seconds...{Color.RESET.value}", end="\r")
        time.sleep(0.01)
    print(" " * 80, end="\r")
