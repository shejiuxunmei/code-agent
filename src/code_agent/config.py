from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


def _load_int(name: str, default: int, minimum: int = 1) -> int:
    raw_value = os.getenv(name, str(default)).strip()
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw_value!r}.") from exc
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}.")
    return value


def _load_float(name: str, default: float) -> float:
    raw_value = os.getenv(name, str(default)).strip()
    try:
        return float(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a float, got {raw_value!r}.") from exc


@dataclass(slots=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    workspace: Path
    max_steps: int
    temperature: float
    command_timeout_seconds: int
    tool_output_limit: int


def load_settings(cwd: Path | None = None, require_model: bool = True) -> Settings:
    cwd = (cwd or Path.cwd()).resolve()
    workspace_raw = os.getenv("CODE_AGENT_WORKSPACE", ".").strip() or "."
    workspace_path = Path(workspace_raw).expanduser()
    if not workspace_path.is_absolute():
        workspace_path = (cwd / workspace_path).resolve()
    else:
        workspace_path = workspace_path.resolve()

    model = os.getenv("CODE_AGENT_MODEL", "").strip()
    if require_model and not model:
        raise ValueError(
            "CODE_AGENT_MODEL is required. Run `python -m code_agent doctor` to list models."
        )

    return Settings(
        base_url=os.getenv("CODE_AGENT_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/"),
        api_key=os.getenv("CODE_AGENT_API_KEY", "lm-studio"),
        model=model,
        workspace=workspace_path,
        max_steps=_load_int("CODE_AGENT_MAX_STEPS", 12),
        temperature=_load_float("CODE_AGENT_TEMPERATURE", 0.1),
        command_timeout_seconds=_load_int("CODE_AGENT_COMMAND_TIMEOUT", 20),
        tool_output_limit=_load_int("CODE_AGENT_TOOL_OUTPUT_LIMIT", 12000, minimum=200),
    )
