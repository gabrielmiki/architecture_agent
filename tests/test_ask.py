"""Stage 1, single turn: the `ask` command answers a question with the model
alone, no knowledge base. Every model call goes through the gateway, so the
turn's tokens and cost are known.

The model is the scripted responder; it answers the task "ask".
"""

import json

import pytest

from conftest import command_runner

QUESTION = "What is the difference between a view and a viewtype?"


def script_answer(workspace, answer: str, cited: list[str]) -> None:
    """Make the scripted model answer the question with these words and
    citations, pretending to use 900 input and 120 output tokens."""
    script = json.loads(workspace["script"].read_text())
    script["ask"] = {
        "output": {"answer": answer, "cited_sections": cited},
        "input_tokens": 900,
        "output_tokens": 120,
    }
    workspace["script"].write_text(json.dumps(script))


@pytest.fixture
def run_ask(workspace):
    return command_runner(workspace, "ask")


def test_answers_with_the_turns_trace_and_cost(workspace, run_ask):
    script_answer(workspace, "A viewtype is a kind of view.", [])

    result = run_ask(QUESTION)

    assert result.returncode == 0, result.stderr
    assert "A viewtype is a kind of view." in result.stdout
    # One model span; Sonnet 5.5 costs $2 / $10 per million tokens:
    # 900 * 2 / 1e6 + 120 * 10 / 1e6 = $0.0030
    assert "model claude-sonnet-5-5: 900 input tokens, 120 output tokens, $0.0030" in result.stdout
    assert "model calls: 1, $0.0030 (900 input tokens, 120 output tokens)" in result.stdout


def test_without_a_knowledge_base_no_section_is_cited(workspace, run_ask):
    # The model has no part of the book in front of it, so a section id it
    # names is made up: it never reaches the answer.
    script_answer(workspace, "See the chapter on views.", ["section:2.4"])

    result = run_ask(QUESTION)

    assert result.returncode == 0, result.stderr
    assert "cited sections: none" in result.stdout
    assert "section:2.4" not in result.stdout
