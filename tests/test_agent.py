from code_agent.agent import AgentSession


def test_sanitize_assistant_text_strips_think_blocks() -> None:
    raw = "<think>internal reasoning</think>\nFinal answer."
    assert AgentSession._sanitize_assistant_text(raw) == "Final answer."
