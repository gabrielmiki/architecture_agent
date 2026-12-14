"""Stage 1, single turn: the `ask` command answers a question with the model
alone, or with a whole chapter in the prompt. Every model call goes through
the gateway, so the turn's tokens and cost are known.

The model is the scripted responder; it answers the task "ask".
"""

import json

import pytest
import yaml

from conftest import approve_everything, command_runner, script_answer

QUESTION = "What is the difference between a view and a viewtype?"


@pytest.fixture
def run_ask(workspace):
    """`ask --stage 1`: the newest stage is Stage 2 (see test_ask_memory.py)."""
    run = command_runner(workspace, "ask")
    return lambda *args: run("--stage", "1", *args)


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
    # names is made up: it is not cited, and the trace notes it.
    script_answer(workspace, "See the chapter on views.", ["section:2.4"])

    result = run_ask(QUESTION)

    assert result.returncode == 0, result.stderr
    assert "cited sections: none" in result.stdout
    assert "dropped section:2.4 is not a section it was shown" in result.stdout


# --- With the whole chapter in the prompt ---------------------------------


@pytest.fixture
def reviewed_chapter(workspace, run_ingest, run_review):
    assert run_ingest("ch02").returncode == 0
    approve_everything(workspace, run_review)


def test_the_prompt_holds_every_section_with_its_id(workspace, reviewed_chapter, monkeypatch):
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages.stage_01_single_turn import ask
    from architecture_agent.whole_chapter import load_chapter_sections

    monkeypatch.setenv("ARCH_AGENT_DATA", str(workspace["data"]))
    monkeypatch.setenv("ARCH_AGENT_REVIEW", str(workspace["review"]))
    script_answer(workspace, "A viewtype is a kind of view.", [])

    class RecordingResponder(ScriptedResponder):
        seen: list = []

        def answer(self, model, request):
            self.seen.append(request)
            return super().answer(model, request)

    responder = RecordingResponder(workspace["script"])
    seen = responder.seen

    sections = load_chapter_sections("ch02")
    ask(QUESTION, ModelGateway(responder), sections)

    prompt = seen[0].prompt
    assert len(sections) > 10
    for section in sections:
        assert f"[{section['id']}]" in prompt
    assert QUESTION in prompt


def test_a_cited_section_of_the_chapter_is_kept(workspace, reviewed_chapter, run_ask):
    script_answer(workspace, "A hedge is a row of bushes.", ["section:2.1.1"])

    result = run_ask("--chapter", "ch02", QUESTION)

    assert result.returncode == 0, result.stderr
    assert "cited sections: section:2.1.1" in result.stdout
    assert "dropped" not in result.stdout


def test_an_invented_section_id_is_not_cited_and_the_trace_notes_it(
    workspace, reviewed_chapter, run_ask
):
    script_answer(workspace, "See the chapter.", ["section:2.1.1", "section:9.9"])

    result = run_ask("--chapter", "ch02", QUESTION)

    assert result.returncode == 0, result.stderr
    assert "cited sections: section:2.1.1\n" in result.stdout
    assert "dropped section:9.9 is not a section it was shown" in result.stdout


def test_tokens_and_cost_are_printed(workspace, reviewed_chapter, run_ask):
    script_answer(workspace, "A hedge.", [])

    result = run_ask("--chapter", "ch02", QUESTION)

    assert "model calls: 1, $0.0030 (900 input tokens, 120 output tokens)" in result.stdout


def test_a_chapter_with_pending_items_is_refused(workspace, run_ingest, run_ask):
    run_ingest("ch02")  # nothing reviewed: every item is pending
    script_answer(workspace, "never asked", [])

    result = run_ask("--chapter", "ch02", QUESTION)

    assert result.returncode != 0
    assert "pending or changed" in result.stderr
    assert "never asked" not in result.stdout


def test_a_chapter_with_a_changed_item_is_refused(workspace, reviewed_chapter, run_ask):
    review_file = workspace["review"] / "ch02.yaml"
    verdicts = yaml.safe_load(review_file.read_text())
    verdicts["concept:bed"]["hash"] = "000000000000"  # the item is not what was judged
    review_file.write_text(yaml.safe_dump(verdicts))
    script_answer(workspace, "never asked", [])

    result = run_ask("--chapter", "ch02", QUESTION)

    assert result.returncode != 0
    assert "concept:bed" in result.stderr


def test_a_chapter_not_ingested_is_refused(workspace, run_ask):
    result = run_ask("--chapter", "ch02", QUESTION)

    assert result.returncode != 0
    assert "not ingested" in result.stderr


def test_the_schema_limits_citations_to_the_ids_the_model_was_shown():
    from architecture_agent.stages.stage_01_single_turn import schema_citing

    schema = schema_citing([{"id": "section:2.1"}, {"id": "section:2.2"}])

    items = schema["properties"]["cited_sections"]["items"]
    assert items["enum"] == ["section:2.1", "section:2.2"]
