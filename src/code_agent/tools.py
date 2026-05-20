from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .config import Settings


MAX_DIRECTORY_ENTRIES = 200
MAX_SEARCH_MATCHES = 200


@dataclass(slots=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., str]

    def as_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def _trim_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    omitted = len(text) - limit
    return f"{text[:limit]}\n\n... <truncated {omitted} characters>"


def _json_result(payload: dict[str, Any], limit: int) -> str:
    return _trim_text(json.dumps(payload, ensure_ascii=False, indent=2), limit)


def resolve_workspace_path(workspace: Path, target: str) -> Path:
    raw_path = Path(target).expanduser()
    resolved = raw_path.resolve() if raw_path.is_absolute() else (workspace / raw_path).resolve()

    try:
        resolved.relative_to(workspace)
    except ValueError as exc:
        raise ValueError(f"Path {target!r} escapes workspace {str(workspace)!r}.") from exc
    return resolved


class ToolKit:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._tools = {
            tool.name: tool
            for tool in [
                ToolDefinition(
                    name="list_directory",
                    description="List files and folders within the workspace.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Relative path inside the workspace. Defaults to '.'.",
                            },
                            "max_depth": {
                                "type": "integer",
                                "description": "How deep to recurse. Defaults to 2.",
                                "minimum": 0,
                                "maximum": 5,
                            },
                        },
                    },
                    handler=self.list_directory,
                ),
                ToolDefinition(
                    name="read_file",
                    description="Read a text file with line numbers.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "Relative file path."},
                            "start_line": {
                                "type": "integer",
                                "description": "1-based start line. Defaults to 1.",
                                "minimum": 1,
                            },
                            "end_line": {
                                "type": "integer",
                                "description": "1-based end line. Defaults to 200.",
                                "minimum": 1,
                            },
                        },
                        "required": ["path"],
                    },
                    handler=self.read_file,
                ),
                ToolDefinition(
                    name="search_text",
                    description="Search for text in files under the workspace using ripgrep when available.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "pattern": {"type": "string", "description": "Text or regex pattern."},
                            "path": {
                                "type": "string",
                                "description": "Relative search root. Defaults to '.'.",
                            },
                        },
                        "required": ["pattern"],
                    },
                    handler=self.search_text,
                ),
                ToolDefinition(
                    name="write_file",
                    description="Write full text content to a file, creating parents when needed.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "Relative file path."},
                            "content": {"type": "string", "description": "Full file content."},
                        },
                        "required": ["path", "content"],
                    },
                    handler=self.write_file,
                ),
                ToolDefinition(
                    name="replace_text",
                    description="Replace existing text in a file.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "Relative file path."},
                            "old_text": {"type": "string", "description": "Text to replace."},
                            "new_text": {"type": "string", "description": "Replacement text."},
                            "count": {
                                "type": "integer",
                                "description": "Maximum number of replacements. 0 means replace all.",
                                "minimum": 0,
                            },
                        },
                        "required": ["path", "old_text", "new_text"],
                    },
                    handler=self.replace_text,
                ),
                ToolDefinition(
                    name="run_command",
                    description="Run a shell command inside the workspace root.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "command": {"type": "string", "description": "Shell command to execute."},
                            "working_directory": {
                                "type": "string",
                                "description": "Relative directory to run in. Defaults to workspace root.",
                            },
                            "timeout_seconds": {
                                "type": "integer",
                                "description": "Timeout in seconds. Defaults to environment setting.",
                                "minimum": 1,
                                "maximum": 300,
                            },
                        },
                        "required": ["command"],
                    },
                    handler=self.run_command,
                ),
            ]
        }

    @property
    def tool_schemas(self) -> list[dict[str, Any]]:
        return [tool.as_openai_tool() for tool in self._tools.values()]

    def invoke(self, name: str, arguments_json: str) -> str:
        tool = self._tools.get(name)
        if tool is None:
            return _json_result(
                {"ok": False, "error": f"Unknown tool {name!r}."},
                self.settings.tool_output_limit,
            )

        try:
            arguments = json.loads(arguments_json or "{}")
        except json.JSONDecodeError as exc:
            return _json_result(
                {"ok": False, "error": f"Tool arguments must be valid JSON: {exc}"},
                self.settings.tool_output_limit,
            )

        try:
            return tool.handler(**arguments)
        except Exception as exc:
            return _json_result(
                {"ok": False, "error": str(exc)},
                self.settings.tool_output_limit,
            )

    def list_directory(self, path: str = ".", max_depth: int = 2) -> str:
        base = resolve_workspace_path(self.settings.workspace, path)
        if not base.exists():
            raise FileNotFoundError(f"{path!r} does not exist.")
        if not base.is_dir():
            raise NotADirectoryError(f"{path!r} is not a directory.")

        lines: list[str] = []
        entries = 0
        start_parts = len(base.parts)

        for current_root, dirnames, filenames in os.walk(base):
            current_path = Path(current_root)
            depth = len(current_path.parts) - start_parts
            if depth > max_depth:
                dirnames[:] = []
                continue

            dirnames.sort()
            filenames.sort()
            relative_root = "." if current_path == base else str(current_path.relative_to(base))
            lines.append(f"[{relative_root}]")

            for directory in dirnames:
                lines.append(f"  {directory}/")
                entries += 1
                if entries >= MAX_DIRECTORY_ENTRIES:
                    return _json_result(
                        {
                            "ok": True,
                            "path": str(base.relative_to(self.settings.workspace)),
                            "output": "\n".join(lines),
                            "truncated": True,
                        },
                        self.settings.tool_output_limit,
                    )

            for filename in filenames:
                lines.append(f"  {filename}")
                entries += 1
                if entries >= MAX_DIRECTORY_ENTRIES:
                    return _json_result(
                        {
                            "ok": True,
                            "path": str(base.relative_to(self.settings.workspace)),
                            "output": "\n".join(lines),
                            "truncated": True,
                        },
                        self.settings.tool_output_limit,
                    )

        relative = "." if base == self.settings.workspace else str(base.relative_to(self.settings.workspace))
        return _json_result(
            {
                "ok": True,
                "path": relative,
                "output": "\n".join(lines) if lines else "(empty directory)",
                "truncated": False,
            },
            self.settings.tool_output_limit,
        )

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        file_path = resolve_workspace_path(self.settings.workspace, path)
        if not file_path.exists():
            raise FileNotFoundError(f"{path!r} does not exist.")
        if not file_path.is_file():
            raise FileNotFoundError(f"{path!r} is not a file.")
        if end_line < start_line:
            raise ValueError("end_line must be greater than or equal to start_line.")

        text = file_path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        start_index = max(start_line - 1, 0)
        end_index = min(end_line, len(lines))
        snippet = [
            f"{line_number:>4}: {line}"
            for line_number, line in enumerate(lines[start_index:end_index], start=start_line)
        ]

        return _json_result(
            {
                "ok": True,
                "path": str(file_path.relative_to(self.settings.workspace)),
                "start_line": start_line,
                "end_line": end_index,
                "total_lines": len(lines),
                "content": "\n".join(snippet),
            },
            self.settings.tool_output_limit,
        )

    def search_text(self, pattern: str, path: str = ".") -> str:
        search_root = resolve_workspace_path(self.settings.workspace, path)
        if not search_root.exists():
            raise FileNotFoundError(f"{path!r} does not exist.")

        if shutil.which("rg"):
            command = [
                "rg",
                "--line-number",
                "--hidden",
                "--glob",
                "!.git",
                "--max-count",
                str(MAX_SEARCH_MATCHES),
                pattern,
                str(search_root),
            ]
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                cwd=self.settings.workspace,
            )
            matches = completed.stdout.strip()
            if completed.returncode not in (0, 1):
                raise RuntimeError(completed.stderr.strip() or "ripgrep failed.")
        else:
            matches = self._search_text_fallback(pattern, search_root)

        relative = "." if search_root == self.settings.workspace else str(search_root.relative_to(self.settings.workspace))
        return _json_result(
            {
                "ok": True,
                "path": relative,
                "pattern": pattern,
                "matches": matches or "(no matches)",
            },
            self.settings.tool_output_limit,
        )

    def _search_text_fallback(self, pattern: str, search_root: Path) -> str:
        lines: list[str] = []
        matches = 0
        for file_path in sorted(search_root.rglob("*")):
            if matches >= MAX_SEARCH_MATCHES:
                break
            if not file_path.is_file():
                continue
            try:
                text = file_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for line_number, line in enumerate(text.splitlines(), start=1):
                if pattern in line:
                    lines.append(
                        f"{file_path.relative_to(self.settings.workspace)}:{line_number}:{line}"
                    )
                    matches += 1
                    if matches >= MAX_SEARCH_MATCHES:
                        break
        return "\n".join(lines)

    def write_file(self, path: str, content: str) -> str:
        file_path = resolve_workspace_path(self.settings.workspace, path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        return _json_result(
            {
                "ok": True,
                "path": str(file_path.relative_to(self.settings.workspace)),
                "bytes_written": len(content.encode("utf-8")),
            },
            self.settings.tool_output_limit,
        )

    def replace_text(self, path: str, old_text: str, new_text: str, count: int = 0) -> str:
        file_path = resolve_workspace_path(self.settings.workspace, path)
        if not file_path.exists():
            raise FileNotFoundError(f"{path!r} does not exist.")

        original = file_path.read_text(encoding="utf-8")
        occurrences = original.count(old_text)
        if occurrences == 0:
            raise ValueError("old_text was not found in the file.")

        replacement_count = min(count, occurrences) if count > 0 else occurrences
        updated = original.replace(old_text, new_text, replacement_count)
        file_path.write_text(updated, encoding="utf-8")
        return _json_result(
            {
                "ok": True,
                "path": str(file_path.relative_to(self.settings.workspace)),
                "occurrences_found": occurrences,
                "occurrences_replaced": replacement_count,
            },
            self.settings.tool_output_limit,
        )

    def run_command(
        self,
        command: str,
        working_directory: str = ".",
        timeout_seconds: int | None = None,
    ) -> str:
        run_dir = resolve_workspace_path(self.settings.workspace, working_directory)
        if not run_dir.exists():
            raise FileNotFoundError(f"{working_directory!r} does not exist.")
        if not run_dir.is_dir():
            raise NotADirectoryError(f"{working_directory!r} is not a directory.")

        timeout = timeout_seconds or self.settings.command_timeout_seconds
        completed = subprocess.run(
            command,
            shell=True,
            cwd=run_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        stdout = completed.stdout.strip()
        stderr = completed.stderr.strip()
        return _json_result(
            {
                "ok": completed.returncode == 0,
                "command": command,
                "working_directory": str(run_dir.relative_to(self.settings.workspace))
                if run_dir != self.settings.workspace
                else ".",
                "exit_code": completed.returncode,
                "stdout": stdout,
                "stderr": stderr,
            },
            self.settings.tool_output_limit,
        )
