from pathlib import Path

import pytest

from code_agent.config import Settings
from code_agent.tools import ToolKit, resolve_workspace_path


def make_settings(workspace: Path) -> Settings:
    return Settings(
        base_url="http://127.0.0.1:1234/v1",
        api_key="lm-studio",
        model="test-model",
        workspace=workspace,
        max_steps=4,
        temperature=0.1,
        command_timeout_seconds=5,
        tool_output_limit=5000,
    )


def test_resolve_workspace_path_rejects_escape(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        resolve_workspace_path(tmp_path, "../outside.txt")


def test_write_then_read_file(tmp_path: Path) -> None:
    toolkit = ToolKit(make_settings(tmp_path))
    toolkit.write_file("notes/example.txt", "alpha\nbeta\ngamma\n")
    output = toolkit.read_file("notes/example.txt", start_line=2, end_line=3)
    assert "beta" in output
    assert "gamma" in output


def test_replace_text_reports_replacement(tmp_path: Path) -> None:
    toolkit = ToolKit(make_settings(tmp_path))
    toolkit.write_file("demo.txt", "one\ntwo\ntwo\n")
    output = toolkit.replace_text("demo.txt", "two", "changed", count=1)
    assert '"occurrences_found": 2' in output
    assert '"occurrences_replaced": 1' in output


def test_list_directory_shows_created_files(tmp_path: Path) -> None:
    toolkit = ToolKit(make_settings(tmp_path))
    toolkit.write_file("src/app.py", "print('hello')\n")
    output = toolkit.list_directory(".")
    assert "src/" in output
    assert "app.py" in output
