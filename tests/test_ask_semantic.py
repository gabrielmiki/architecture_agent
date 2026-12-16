"""Stage 3, semantic layer: `ask` resolves the question to the concepts and
cards it names, before searching, and the sections that define them come first.

The knowledge base is the made-up chapters of the fixtures. "hedge" is a
concept of Chapter 2 whose synonym "hedgerow" Chapter 1 defines on its own;
"bed" has the synonym "garden bed". The model is the scripted responder and
the embedder the word-matching stand-in, so a question that shares no word
with a passage finds nothing by search: what it reaches, it reaches by
resolution.
"""

import pytest

from conftest import script_answer


@pytest.fixture
def asked(workspace, backend):
    """`ask(question)` of Stage 3 in this process: the answer and the request the model got."""
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages.stage_03_semantic_layer import ask

    class RecordingResponder(ScriptedResponder):
        def __init__(self, script):
            super().__init__(script)
            self.seen = []

        def answer(self, model, request):
            self.seen.append(request)
            return super().answer(model, request)

    script_answer(workspace, "A hedge, said the model.", [])
    responder = RecordingResponder(workspace["script"])

    def run(question):
        answer = ask(question, ModelGateway(responder), backend)
        return answer, responder.seen[-1]

    return run


def resolved(answer) -> str:
    [span] = [span for span in answer.trace if span.kind == "resolve"]
    return span.detail


def concept_line(answer) -> str:
    """What was resolved to the concept: the first line of the span."""
    return resolved(answer).split("; ")[0]


def test_a_concept_named_in_the_question_brings_the_sections_that_define_it_first(asked):
    answer, request = asked("Tell me about hedges")  # shares no word with any passage

    # Chapter 1 defines it in 1.1, Chapter 2 in 2.1.1 and 2.1.3 (2.1.5 through its synonym).
    assert answer.recalled[:4] == ["section:1.1", "section:2.1.1", "section:2.1.3", "section:2.1.5"]
    assert "A hedge is a row of bushes." in request.prompt


def test_the_trace_says_what_was_resolved_and_the_sections_it_added(asked):
    answer, _ = asked("Tell me about hedges")

    assert resolved(answer).startswith("concept:hedge (section:1.1, section:2.1.1, section:2.1.3, section:2.1.5)")


def test_a_synonym_reaches_the_same_concept_and_sections_as_its_name(asked):
    by_name, _ = asked("Tell me about hedges")
    by_synonym, _ = asked("Tell me about hedgerows")

    assert concept_line(by_synonym) == concept_line(by_name)
    assert by_synonym.recalled[:4] == by_name.recalled[:4]


def test_a_name_of_several_words_is_found_whatever_the_case_or_the_plural(asked):
    answer, _ = asked("Tell me about GARDEN BEDS")

    assert resolved(answer).startswith("concept:bed (section:2.5.2")


def test_a_word_that_only_contains_a_name_does_not_resolve_to_it(asked):
    answer, _ = asked("Tell me about bedrock")

    assert [span for span in answer.trace if span.kind == "resolve"] == []


def test_a_question_that_names_no_concept_is_answered_as_in_stage_2(workspace, backend, asked):
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages import stage_02_memory

    # No word of a card's name: "garden" would name the Garden Views card.
    question = "What keeps the goats out?"
    stage_2 = stage_02_memory.ask(question, ModelGateway(ScriptedResponder(workspace["script"])), backend)

    answer, _ = asked(question)

    assert answer.recalled == stage_2.recalled
    assert [span.kind for span in answer.trace] == [span.kind for span in stage_2.trace]


def test_resolved_sections_are_capped(asked, monkeypatch):
    from architecture_agent import config

    monkeypatch.setattr(config, "RESOLVED_SECTIONS", 1)

    answer, _ = asked("Tell me about hedges")

    assert concept_line(answer) == "concept:hedge (section:1.1)"
    assert answer.recalled[0] == "section:1.1"


def test_a_section_is_shown_once_and_only_a_shown_section_can_be_cited(asked):
    # The search finds 2.1.3 too: it is still in the prompt once.
    answer, request = asked("Tell me about hedges and what keeps the goats out")

    assert len(answer.recalled) == len(set(answer.recalled))
    assert request.prompt.count("[section:2.1.3] 2.1.3") == 1
    allowed = request.schema["properties"]["cited_sections"]["items"]["enum"]
    assert allowed == answer.recalled


# --- Cards ---------------------------------------------------------------------


def test_a_style_named_in_the_question_puts_its_card_in_the_prompt(asked):
    answer, request = asked("Tell me about the hedge style")

    assert "Hedge Style (style:2.1)" in request.prompt
    assert "purpose: Keeping goats out. [section:2.1.3]" in request.prompt
    assert "relation_to_other_styles: A kind of fence. [section:2.1.5]" in request.prompt
    assert request.prompt.index("Hedge Style (style:2.1)") < request.prompt.index("Question:")


def test_a_card_is_found_by_its_name_or_by_its_name_without_the_last_word(asked):
    by_name, request = asked("Tell me about Garden Views")
    by_stem, _ = asked("Tell me about the garden")

    assert "Garden Views (viewtype:module)" in request.prompt
    assert resolved(by_stem).startswith("viewtype:module (section:2.5")
    assert resolved(by_stem) == resolved(by_name)


def test_the_sections_of_the_card_are_shown_and_citable_and_the_trace_lists_the_card(asked):
    answer, request = asked("Tell me about the hedge style")

    for number in ("2.1", "2.1.2", "2.1.3", "2.1.4", "2.1.5"):
        assert f"section:{number}" in answer.recalled
    # The concept already brought 2.1.3 and 2.1.5, so the card adds the other three.
    assert resolved(answer).endswith("; style:2.1 (section:2.1, section:2.1.2, section:2.1.4)")
    allowed = request.schema["properties"]["cited_sections"]["items"]["enum"]
    assert allowed == answer.recalled
    assert len(answer.recalled) == len(set(answer.recalled))


def test_a_card_adds_its_sections_after_the_concepts_and_even_past_the_cap(asked, monkeypatch):
    from architecture_agent import config

    monkeypatch.setattr(config, "RESOLVED_SECTIONS", 1)

    answer, _ = asked("Tell me about the hedge style")

    # The concept is held to one section, the card keeps all of its own.
    assert answer.recalled[:6] == [
        "section:1.1", "section:2.1", "section:2.1.2", "section:2.1.3", "section:2.1.4", "section:2.1.5"
    ]


def test_a_question_that_names_no_card_has_no_card_in_the_prompt(asked):
    _, request = asked("Tell me about hedgerows")  # a concept, no card

    assert "(style:" not in request.prompt
    assert "(viewtype:" not in request.prompt


# --- Telling things apart ------------------------------------------------------


def block(prompt: str, title: str) -> str:
    """The part of the prompt that starts with this title, up to the next blank line."""
    [found] = [part for part in prompt.split("\n\n") if part.startswith(title)]
    return found


def test_a_concept_is_in_the_prompt_with_its_definitions_each_labelled_by_chapter(asked):
    _, request = asked("Tell me about hedges")

    hedge = block(request.prompt, "Concept: hedge (concept:hedge)")
    assert "ch02: A row of bushes. [section:2.1.1]" in hedge
    assert "ch01: A hedge by a field. [section:1.1]" in hedge


def test_several_things_in_one_question_each_keep_their_own_label_and_definition(asked):
    _, request = asked("What is the difference between a hedge, a garden bed and garden views?")

    hedge = block(request.prompt, "Concept: hedge")
    bed = block(request.prompt, "Concept: bed")
    views = block(request.prompt, "Viewtype card: Garden Views (viewtype:module)")
    assert "Soil kept for planting." in bed and "Soil kept for planting." not in hedge
    assert "A row of bushes." in hedge and "A row of bushes." not in bed
    assert "Beds. [section:2.5.2]" in views
    assert "Style card: Hedge Style (style:2.1)" in request.prompt


def test_a_definition_names_its_section_only_when_the_section_is_shown(asked, monkeypatch):
    from architecture_agent import config

    monkeypatch.setattr(config, "RESOLVED_SECTIONS", 1)  # only 1.1 of the hedge's four is shown

    _, request = asked("Tell me about hedges")

    hedge = block(request.prompt, "Concept: hedge")
    assert "ch01: A hedge by a field. [section:1.1]" in hedge
    assert "ch02: A row of bushes." in hedge and "[section:2.1.1]" not in hedge


def test_the_defining_sections_of_everything_named_are_shown_and_citable(asked):
    answer, request = asked("What is the difference between a hedge and a garden bed?")

    assert {"section:2.1.1", "section:2.5.2"} <= set(answer.recalled)
    allowed = request.schema["properties"]["cited_sections"]["items"]["enum"]
    assert allowed == answer.recalled


# --- Through the commands ----------------------------------------------------


def test_the_newest_stage_is_stage_3_and_the_command_shows_what_was_resolved(
    workspace, loaded, run_ask
):
    script_answer(workspace, "A hedge.", ["section:2.1.1"])

    result = run_ask("Tell me about hedges")

    assert result.returncode == 0, result.stderr
    assert "  resolve concept:hedge (section:1.1, section:2.1.1" in result.stdout
    assert "cited sections: section:2.1.1" in result.stdout


def test_stage_3_is_scored_and_compared_with_stage_2(workspace, loaded, command_runner_for, tmp_path):
    import json

    import yaml

    questions = tmp_path / "questions.yaml"
    questions.write_text(
        yaml.safe_dump(
            {
                "questions": [
                    {
                        "id": "own:1",
                        "asks": "Tell me about hedges",
                        "sections": ["section:2.1.1"],
                        "reviewed": True,
                    }
                ]
            }
        )
    )
    script_answer(workspace, "A hedge.", ["section:2.1.1"])
    evaluate = command_runner_for("evaluate", ARCH_AGENT_EVAL=str(questions))
    assert evaluate("stage_02").returncode == 0

    result = evaluate("stage_03")

    assert result.returncode == 0, result.stderr
    assert "against stage_02: recall" in result.stdout
    assert (workspace["data"] / "evaluation" / "stage_03.json").exists()
    assert json.loads((workspace["data"] / "evaluation" / "stage_03.json").read_text())["recall"] == 1.0


def test_the_command_shows_the_card_in_the_trace(workspace, loaded, run_ask):
    script_answer(workspace, "A hedge style.", ["section:2.1.2"])

    result = run_ask("Tell me about the hedge style")

    assert result.returncode == 0, result.stderr
    assert "style:2.1 (section:2.1, section:2.1.2" in result.stdout
    assert "cited sections: section:2.1.2" in result.stdout
