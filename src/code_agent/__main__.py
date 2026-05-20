from __future__ import annotations

import argparse
import sys

from .agent import AgentSession
from .client import build_client
from .config import load_settings
from .tools import ToolKit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Minimal local code agent")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("doctor", help="Check LM Studio connection and list models.")

    chat_parser = subparsers.add_parser("chat", help="Run the agent in interactive or one-shot mode.")
    chat_parser.add_argument("prompt", nargs="*", help="Optional one-shot prompt.")
    chat_parser.add_argument(
        "--quiet-tools",
        action="store_true",
        help="Do not print tool calls while the agent runs.",
    )
    return parser


def run_doctor() -> int:
    settings = load_settings(require_model=False)
    client = build_client(settings)
    models = client.models.list()
    model_ids = [model.id for model in models.data]

    print(f"Base URL: {settings.base_url}")
    print(f"Workspace: {settings.workspace}")
    print(f"Configured model: {settings.model}")
    print("Available models:")
    if not model_ids:
        print("- (none returned)")
    else:
        for model_id in model_ids:
            marker = " <- configured" if model_id == settings.model else ""
            print(f"- {model_id}{marker}")

    if not settings.model:
        print("\nTip: set CODE_AGENT_MODEL to one of the IDs above.")
        return 0

    if settings.model not in model_ids:
        print("\nWarning: configured model was not returned by the server.")
        return 1
    return 0


def run_chat(prompt_parts: list[str], quiet_tools: bool) -> int:
    settings = load_settings()
    client = build_client(settings)
    toolkit = ToolKit(settings)

    def on_tool_call(name: str, arguments: dict[str, object]) -> None:
        if quiet_tools:
            return
        print(f"\n[tool] {name}")
        if arguments:
            print(arguments)

    session = AgentSession(
        client=client,
        settings=settings,
        toolkit=toolkit,
        tool_callback=on_tool_call,
    )

    if prompt_parts:
        result = session.ask(" ".join(prompt_parts))
        print(result.answer)
        return 0

    print("Interactive mode. Type 'exit' or 'quit' to stop.")
    while True:
        try:
            user_input = input("\nYou> ").strip()
        except EOFError:
            print()
            return 0

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            return 0

        result = session.ask(user_input)
        print(f"\nAgent> {result.answer}")


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    command = args.command or "chat"

    try:
        if command == "doctor":
            return run_doctor()
        if command == "chat":
            return run_chat(getattr(args, "prompt", []), getattr(args, "quiet_tools", False))
        parser.print_help()
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
