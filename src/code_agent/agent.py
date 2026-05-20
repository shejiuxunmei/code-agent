from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from openai import OpenAI

from .config import Settings
from .tools import ToolKit


SYSTEM_PROMPT = """You are a local code agent working inside a user workspace.

Rules:
- Prefer inspecting files before modifying them.
- Use tools when they reduce uncertainty.
- Keep edits minimal and directly relevant to the user request.
- Stay inside the workspace.
- Do not reveal hidden reasoning, chain-of-thought, or <think> blocks.
- When you are done, give a concise final answer with what you changed or learned.
- If a tool fails, reason about the failure and either recover or explain the blocker.
"""


THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


@dataclass(slots=True)
class AgentResult:
    answer: str
    steps_taken: int


class AgentSession:
    def __init__(
        self,
        client: OpenAI,
        settings: Settings,
        toolkit: ToolKit,
        tool_callback: Callable[[str, dict[str, object]], None] | None = None,
    ) -> None:
        self.client = client
        self.settings = settings
        self.toolkit = toolkit
        self.tool_callback = tool_callback
        self.messages: list[dict[str, object]] = [
            {
                "role": "system",
                "content": self._build_system_prompt(settings.workspace),
            }
        ]

    def _build_system_prompt(self, workspace: Path) -> str:
        return f"{SYSTEM_PROMPT}\nWorkspace root: {workspace}"

    def ask(self, user_message: str) -> AgentResult:
        self.messages.append({"role": "user", "content": user_message})

        for step in range(1, self.settings.max_steps + 1):
            response = self.client.chat.completions.create(
                model=self.settings.model,
                messages=self.messages,
                tools=self.toolkit.tool_schemas,
                tool_choice="auto",
                temperature=self.settings.temperature,
            )
            message = response.choices[0].message
            assistant_content = self._sanitize_assistant_text(message.content or "")

            assistant_payload: dict[str, object] = {
                "role": "assistant",
                "content": assistant_content,
            }
            if message.tool_calls:
                assistant_payload["tool_calls"] = [
                    {
                        "id": tool_call.id,
                        "type": tool_call.type,
                        "function": {
                            "name": tool_call.function.name,
                            "arguments": tool_call.function.arguments,
                        },
                    }
                    for tool_call in message.tool_calls
                ]
            self.messages.append(assistant_payload)

            if not message.tool_calls:
                return AgentResult(answer=assistant_content, steps_taken=step)

            for tool_call in message.tool_calls:
                tool_name = tool_call.function.name
                arguments = self._parse_tool_arguments(tool_call.function.arguments)
                if self.tool_callback is not None:
                    self.tool_callback(tool_name, arguments)
                tool_result = self.toolkit.invoke(tool_name, tool_call.function.arguments)
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": tool_result,
                    }
                )

        raise RuntimeError(
            f"Agent reached the maximum number of steps ({self.settings.max_steps}) without finishing."
        )

    @staticmethod
    def _parse_tool_arguments(arguments_json: str) -> dict[str, object]:
        try:
            parsed = json.loads(arguments_json or "{}")
        except json.JSONDecodeError:
            return {"_raw": arguments_json}
        if isinstance(parsed, dict):
            return parsed
        return {"_value": parsed}

    @staticmethod
    def _sanitize_assistant_text(text: str) -> str:
        cleaned = THINK_BLOCK_RE.sub("", text).strip()
        return cleaned or text.strip()
