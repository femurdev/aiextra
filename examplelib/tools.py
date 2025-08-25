import os
import re
import json
import subprocess
import requests
from typing import Dict, Any, List, Callable, Optional
import time
from .core import OpenAITool
from .utils import print_colored, Color
import os

class UtilityFunctions:
    def __init__(self, project_directory: str = ""):
        self.project_directory = project_directory
        self.context_file = os.path.join(project_directory, ".ai_context.json")
        if project_directory and not os.path.exists(self.context_file):
            with open(self.context_file, 'w') as file:
                json.dump({}, file, indent=4)

    def get_full_path(self, file_path: str) -> str:
        """Convert a relative path to an absolute path within the project directory."""
        if not self.project_directory or self.project_directory in file_path:
            return file_path
        return os.path.join(self.project_directory, file_path)

    def execute_command(self, directory: str, command: str, timeout: Optional[int] = 120):
        """Execute a shell command in the specified directory, with optional timeout."""
        try:
            if timeout is None:
                timeout = 120
            if timeout > 120:
                timeout = 120
            result = subprocess.run(
                command,
                cwd=self.get_full_path(directory),
                check=True,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return result.stdout.splitlines()
        except subprocess.TimeoutExpired:
            return "Command execution timed out."
        except subprocess.CalledProcessError as e:
            return f"Command execution failed: {e.stderr.strip()}"
        except Exception as e:
            return f"Command execution failed: {e}"

    def read_file(self, file_path: str, line_start: int = -1, line_end: int = -1, binary_mode: bool = False) -> List[str]:
        """Read lines from a file. Supports binary mode and line range selection."""
        try:
            mode = 'rb' if binary_mode else 'r'
            with open(self.get_full_path(file_path), mode, encoding=None if binary_mode else 'utf-8') as file:
                content = file.readlines() if not binary_mode else file.read()
                if binary_mode:
                    return [content]
                if line_start == -1 and line_end == -1:
                    return content
                return content[line_start:line_end + 1]
        except FileNotFoundError:
            return [f"File not found: {self.get_full_path(file_path)}"]
        except Exception as e:
            return [f"Error reading file: {str(e)}"]

    def write_file(self, file_path: str, content: str, append: bool = False) -> bool:
        """Write content to a file, with an option to append."""
        try:
            full_path = self.get_full_path(file_path)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            mode = 'a' if append else 'w'
            with open(full_path, mode, encoding='utf-8') as file:
                file.write(content)
            return True
        except Exception as e:
            print(f"Error writing to file: {str(e)}")
            return False

    def read_url(self, url: str, reader_mode: bool = False, headers: Optional[Dict[str, str]] = None, cache: bool = False) -> str:
        """Read content from a URL with optional reader mode, headers, and caching."""
        try:
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            content = response.text

            if reader_mode:
                content = re.sub('<[^<]+?>', '', content)
                content = re.sub('\s+', ' ', content).strip()

            return content
        except requests.RequestException as e:
            raise RuntimeError(f"Error fetching URL: {str(e)}")

    def regex_search(self, file_path: str, pattern: str, case_sensitive: bool = False, replace_with: Optional[str] = None) -> List[Dict[str, Any]]:
        """Search for a regex pattern in a file, with optional replacement."""
        try:
            with open(self.get_full_path(file_path), 'r', encoding='utf-8') as file:
                content = file.read()

            flags = 0 if case_sensitive else re.IGNORECASE
            matches = []

            for i, line in enumerate(content.splitlines()):
                for match in re.finditer(pattern, line, flags):
                    matches.append({
                        'line_number': i + 1,
                        'match': match.group(0),
                        'start': match.start(),
                        'end': match.end(),
                        'line': line
                    })

            if replace_with is not None:
                new_content = re.sub(pattern, replace_with, content, flags=flags)
                with open(self.get_full_path(file_path), 'w', encoding='utf-8') as file:
                    file.write(new_content)

            return matches
        except Exception as e:
            return [{"error":f"Error during regex search: {str(e)}"}]

    def copy_file(self, source: str, destination: str) -> bool:
        """Copy a file from source to destination."""
        try:
            full_source = self.get_full_path(source)
            full_destination = self.get_full_path(destination)
            os.makedirs(os.path.dirname(full_destination), exist_ok=True)
            with open(full_source, 'rb') as src, open(full_destination, 'wb') as dest:
                dest.write(src.read())
            return True
        except Exception as e:
            print(f"Error copying file: {str(e)}")
            return False

    def delete_file(self, file_path: str) -> bool:
        """Delete a specified file."""
        try:
            full_path = self.get_full_path(file_path)
            os.remove(full_path)
            return True
        except FileNotFoundError:
            print(f"File not found: {self.get_full_path(file_path)}")
        except Exception as e:
            print(f"Error deleting file: {str(e)}")
        return False

    def create_directory(self, directory_path: str) -> bool:
        """Create a directory, including parent directories."""
        try:
            full_path = self.get_full_path(directory_path)
            os.makedirs(full_path, exist_ok=True)
            return True
        except Exception as e:
            print(f"Error creating directory: {str(e)}")
            return False

    def list_directory(self, directory_path: str) -> List[str]:
        """List contents of a directory."""
        try:
            full_path = self.get_full_path(directory_path)
            return [item for item in os.listdir(full_path) if not item.startswith('.ai')]
        except FileNotFoundError:
            return [f"Directory not found: {self.get_full_path(directory_path)}"]
        except Exception as e:
            return [f"Error listing directory: {str(e)}"]

    def system_disk_usage(self) -> Dict[str, str]:
        """Get disk usage statistics."""
        try:
            statvfs = os.statvfs('/')
            total = statvfs.f_frsize * statvfs.f_blocks
            free = statvfs.f_frsize * statvfs.f_bfree
            used = total - free
            return {
                'total': f"{total / (1024**3):.2f} GB",
                'used': f"{used / (1024**3):.2f} GB",
                'free': f"{free / (1024**3):.2f} GB"
            }
        except Exception as e:
            return {"error":f"Error retrieving disk usage: {str(e)}"}

    def get_file_metadata(self, file_path: str) -> Dict[str, Any]:
        """Fetch metadata for a file."""
        try:
            full_path = self.get_full_path(file_path)
            stats = os.stat(full_path)
            return {
                'size': stats.st_size,
                'created': time.ctime(stats.st_ctime),
                'modified': time.ctime(stats.st_mtime)
            }
        except FileNotFoundError:
            return {"error":f"File not found: {self.get_full_path(file_path)}"}
        except Exception as e:
            return {"error":f"Error retrieving file metadata: {str(e)}"}

    def update_context(self, key: str, value: Any) -> Dict[str, Any]:
        """Update the AI context with new information."""
        if not self.project_directory:
            return {"error": "No project directory set"}

        try:
            context = {}
            if os.path.exists(self.context_file):
                with open(self.context_file, 'r') as file:
                    context = json.load(file)

            context[key] = value

            with open(self.context_file, 'w') as file:
                json.dump(context, file, indent=4)

            return context
        except Exception as e:
            return {"error": str(e)}

    def get_context(self, key: str, default: Any = None) -> Any:
        """Get a value from the context."""
        if not self.project_directory:
            return default

        try:
            if os.path.exists(self.context_file):
                with open(self.context_file, 'r') as file:
                    context = json.load(file)
                    return context.get(key, default)
            return default
        except Exception:
            return default

    def get_project_structure(self) -> str:
        """Get a summary of the project directory structure."""
        if not self.project_directory:
            return "No project directory set."

        structure = []
        for root, dirs, files in os.walk(self.project_directory):
            relpath = os.path.relpath(root, self.project_directory)

            # Decide which subdirs we will *skip recursing into*
            skip_dirs = [d for d in dirs if d.startswith(".") or "env" in d]

            # Remove them from dirs[:] so os.walk won't go deeper
            dirs[:] = [d for d in dirs if d not in skip_dirs]

            # Add files from the current dir
            for f in files:
                if f == ".ai_context.json":
                    continue
                structure.append(os.path.join(relpath, f))

            # Explicitly add the skipped directories to the structure (but without contents)
            for d in skip_dirs:
                structure.append(f"Directory: {os.path.relpath(os.path.join(root, d), self.project_directory)}")

                # with open(os.path.join(root, f), 'r', encoding='utf-8', errors='ignore') as file:
                #     try:
                #         preview = file.read(100).replace('\n', ' ').replace('\r', ' ')
                #         structure[-1] += (f" # Preview: {preview}...")
                #     except Exception:
                #         continue

        return "\n".join(structure) # herehere

    def status_update(self, status: str) -> str:
        """Update the status of the AI assistant."""
        return "success"

def register_builtin_tools(utils: UtilityFunctions) -> List[OpenAITool]:
    """Register all built-in tools based on the utility functions."""
    tools = []

    # Execute Command Tool
    tools.append(OpenAITool(
        name="execute_command",
        func=utils.execute_command,
        description="Execute a shell command in the specified directory.",
        parameters={
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Directory to execute the command in."},
                "command": {"type": "string", "description": "Command to execute."},
                "timeout": {"type": "integer", "description": "Optional timeout in seconds."}
            },
            "required": ["directory", "command"]
        }
    ))

    # Read File Tool
    tools.append(OpenAITool(
        name="read_file",
        func=utils.read_file,
        description="Read lines from a file. Supports binary mode and line range selection.",
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the file to read."},
                "line_start": {"type": "integer", "description": "Line to start reading from. -1 means start from the beginning."},
                "line_end": {"type": "integer", "description": "Line to end reading at. -1 means read until the end."},
                "binary_mode": {"type": "boolean", "description": "Whether to read the file in binary mode."}
            },
            "required": ["file_path"]
        }
    ))

    # Write File Tool
    tools.append(OpenAITool(
        name="write_file",
        func=utils.write_file,
        description="Write content to a file, with an option to append.",
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the file to write to."},
                "content": {"type": "string", "description": "Content to write to the file."},
                "append": {"type": "boolean", "description": "Whether to append to the file instead of overwriting."}
            },
            "required": ["file_path", "content"]
        }
    ))

    # Read URL Tool
    tools.append(OpenAITool(
        name="read_url",
        func=utils.read_url,
        description="Read content from a URL with optional reader mode (reccomended), headers, and caching.",
        parameters={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The URL to read from."},
                "reader_mode": {"type": "boolean", "description": "Whether to strip HTML tags for readability."},
                "headers": {"type": "object", "description": "Optional headers to include in the request."},
                "cache": {"type": "boolean", "description": "Whether to cache the result."}
            },
            "required": ["url"]
        }
    ))

    # Regex Search Tool
    tools.append(OpenAITool(
        name="regex_search",
        func=utils.regex_search,
        description="Search for a regex pattern in a file, with optional replacement.",
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the file to search in."},
                "pattern": {"type": "string", "description": "Regex pattern to search for."},
                "case_sensitive": {"type": "boolean", "description": "Whether the search should be case-sensitive."},
                "replace_with": {"type": "string", "description": "Optional replacement for matched patterns."}
            },
            "required": ["file_path", "pattern"]
        }
    ))

    # Copy File Tool
    tools.append(OpenAITool(
        name="copy_file",
        func=utils.copy_file,
        description="Copy a file from source to destination.",
        parameters={
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Path to the source file."},
                "destination": {"type": "string", "description": "Path to the destination file."}
            },
            "required": ["source", "destination"]
        }
    ))

    # Delete File Tool
    tools.append(OpenAITool(
        name="delete_file",
        func=utils.delete_file,
        description="Delete a specified file.",
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the file to delete."}
            },
            "required": ["file_path"]
        }
    ))

    # Create Directory Tool
    tools.append(OpenAITool(
        name="create_directory",
        func=utils.create_directory,
        description="Create a directory, including parent directories.",
        parameters={
            "type": "object",
            "properties": {
                "directory_path": {"type": "string", "description": "Path to the directory to create."}
            },
            "required": ["directory_path"]
        }
    ))

    # List Directory Tool
    tools.append(OpenAITool(
        name="list_directory",
        func=utils.list_directory,
        description="List contents of a directory.",
        parameters={
            "type": "object",
            "properties": {
                "directory_path": {"type": "string", "description": "Path to the directory to list."}
            },
            "required": ["directory_path"]
        }
    ))

    # Disk Usage Tool
    tools.append(OpenAITool(
        name="system_disk_usage",
        func=utils.system_disk_usage,
        description="Get disk usage statistics.",
        parameters={
            "type": "object",
            "properties": {}
        }
    ))

    # File Metadata Tool
    tools.append(OpenAITool(
        name="get_file_metadata",
        func=utils.get_file_metadata,
        description="Fetch metadata for a file.",
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the file to fetch metadata for."}
            },
            "required": ["file_path"]
        }
    ))

    # Update Context Tool
    tools.append(OpenAITool(
        name="update_context",
        func=utils.update_context,
        description="Update the AI context with new information. Use this to brainstorm with the ideas key.",
        parameters={
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Context key to update."},
                "value": {"type": "string", "description": "New value for the context key."}
            },
            "required": ["key", "value"]
        }
    ))

    # Get Context Tool
    # tools.append(OpenAITool(
    #     name="get_context",
    #     func=utils.get_context,
    #     description="Get a value from the context.",
    #     parameters={
    #         "type": "object",
    #         "properties": {
    #             "key": {"type": "string", "description": "Context key to retrieve."},
    #             "default": {"type": "string", "description": "Default value if key is not found."}
    #         },
    #         "required": ["key"]
    #     }
    # ))

    # Status Update Tool
    tools.append(OpenAITool(
        name="status_update",
        func=utils.status_update,
        description="Update the user on the status of the AI assistant. Try to do this once per major change or addition.",
        parameters={
            "type": "object",
            "properties": {
                "status": {"type": "string", "description": "Status message to display."}
            },
            "required": ["status"]
        }
    ))

    # Project Structure Tool
    tools.append(OpenAITool(
        name="get_project_structure",
        func=utils.get_project_structure,
        description="Get a summary of the project directory structure.",
        parameters={
            "type": "object",
            "properties": {}
        }
    ))

    return tools

    # list of tools by name:
        # execute_command, read_file, write_file, read_url, regex_search, copy_file, delete_file, create_directory, list_directory, system_disk_usage, get_file_metadata, update_context, get_context, status_update, get_project_structure
