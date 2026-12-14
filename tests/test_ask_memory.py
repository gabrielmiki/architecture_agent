"""Stage 2, memory: `ask` searches the loaded passages, brings in the whole
section of each match, and answers from those sections.

The knowledge base is the made-up chapters of the fixtures, ingested,
approved and loaded with the real commands. The model is the scripted
responder and the embedder the word-matching stand-in: a question that shares
words with a passage finds it.
"""

import pytest

from conftest import approve_everything, script_answer

# Shares its words with section 2.1.3, "What the Hedge Style Is For".
GOATS = "What keeps the goats out of the garden?"


@pytest.fixture
def loaded(workspace, run_ingest, run_review, command_runner_for):
    """Both chapters ingested, approved and loaded into the knowledge base."""
    for chapter in ("ch02", "ch01"):
        assert run_ingest(chapter).returncode == 0
        approve_everything(workspace, run_review, chapter)
    result = command_runner_for("load")()
    assert result.returncode == 0, result.stderr


def test_the_answer_shows_the_sections_recalled_and_their_scores(workspace, loaded, run_ask):
    script_answer(workspace, "A hedge.", [])

    result = run_ask(GOATS)

    assert result.returncode == 0, result.stderr
    [recall] = [line for line in result.stdout.splitlines() if line.startswith("  recall ")]
    first_hit = recall.removeprefix("  recall ").split(", ")[0]
    assert first_hit.startswith("section:2.1.3 (0.")


def test_a_recalled_section_can_be_cited(workspace, loaded, run_ask):
    script_answer(workspace, "A hedge keeps them out.", ["section:2.1.3"])

    result = run_ask(GOATS)

    assert "cited sections: section:2.1.3" in result.stdout
    assert "dropped" not in result.stdout


def test_a_section_that_was_not_recalled_is_not_cited_and_the_trace_notes_it(
    workspace, loaded, run_ask
):
    # "Lawns" shares no word with the question: it is in the book, not recalled.
    script_answer(workspace, "Lawns.", ["section:2.1.3", "section:1.2"])

    result = run_ask(GOATS)

    assert "cited sections: section:2.1.3\n" in result.stdout
    assert "dropped section:1.2 is not a section it was shown" in result.stdout


def test_stage_1_can_still_be_asked(workspace, loaded, command_runner_for):
    script_answer(workspace, "A viewtype is a kind of view.", ["section:2.1.3"])

    result = command_runner_for("ask")("--stage", "1", GOATS)

    assert result.returncode == 0, result.stderr
    assert "A viewtype is a kind of view." in result.stdout
    assert "recall" not in result.stdout  # Stage 1 recalls nothing
    assert "cited sections: none" in result.stdout


def test_without_a_loaded_knowledge_base_it_says_to_load(workspace, run_ask):
    script_answer(workspace, "never asked", [])

    result = run_ask(GOATS)

    assert result.returncode != 0
    assert "run `load` first" in result.stderr
    assert "never asked" not in result.stdout


# --- What the model is given ------------------------------------------------


@pytest.fixture
def asked(workspace, loaded, monkeypatch):
    """`ask(question)` in this process, with the request the model got and the answer."""
    from architecture_agent.embedder import WordBagEmbedder
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.sqlite_backend import SqliteBackend
    from architecture_agent.stages.stage_02_memory import ask

    class RecordingResponder(ScriptedResponder):
        def __init__(self, script):
            super().__init__(script)
            self.seen = []

        def answer(self, model, request):
            self.seen.append(request)
            return super().answer(model, request)

    script_answer(workspace, "A hedge.", [])
    responder = RecordingResponder(workspace["script"])
    backend = SqliteBackend(workspace["data"] / "knowledge.sqlite", WordBagEmbedder())

    def run(question):
        answer = ask(question, ModelGateway(responder), backend)
        return answer, responder.seen[-1]

    return run


def test_the_prompt_holds_the_whole_section_of_each_match_once(asked):
    # Both 2.1.3 passages match this question: the section is still shown once.
    answer, request = asked("Where do the birds and the cats and the snow and the hens go?")

    assert answer.recalled[0] == "section:2.1.3"
    assert request.prompt.count("[section:2.1.3]") == 1
    # the whole section, from its first words to its last
    assert "A hedge keeps the goats out." in request.prompt
    assert "when the autumn rain comes." in request.prompt
    for section_id in answer.recalled:
        assert request.prompt.count(f"[{section_id}]") == 1


def test_the_model_may_cite_only_the_sections_in_the_prompt(asked):
    answer, request = asked(GOATS)

    allowed = request.schema["properties"]["cited_sections"]["items"]["enum"]
    assert allowed == answer.recalled


def test_the_model_is_told_to_say_when_the_sections_do_not_answer(asked):
    _, request = asked(GOATS)

    assert "do not answer the question, say so" in request.system
