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
def backend(workspace, loaded):
    from architecture_agent.embedder import WordBagEmbedder
    from architecture_agent.sqlite_backend import SqliteBackend

    return SqliteBackend(workspace["data"] / "knowledge.sqlite", WordBagEmbedder())


@pytest.fixture
def asked(workspace, backend):
    """`ask(question, session)` in this process, with the answer and the request the model got."""
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages.stage_02_memory import ask

    class RecordingResponder(ScriptedResponder):
        def __init__(self, script):
            super().__init__(script)
            self.seen = []

        def answer(self, model, request):
            self.seen.append(request)
            return super().answer(model, request)

    script_answer(workspace, "A hedge, said the model.", [])
    responder = RecordingResponder(workspace["script"])

    def run(question, session=None):
        answer = ask(question, ModelGateway(responder), backend, session)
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


# --- Study sessions ---------------------------------------------------------


def test_a_follow_up_has_the_last_three_turns_of_its_session_and_no_older_ones(asked):
    for question in ("Alpha goats?", "Bravo goats?", "Charlie goats?", "Delta goats?"):
        asked(question, session="garden")

    _, request = asked("Echo goats?", session="garden")

    for kept in ("Bravo goats?", "Charlie goats?", "Delta goats?"):
        assert kept in request.prompt
    assert "Alpha goats?" not in request.prompt
    assert request.prompt.count("A hedge, said the model.") == 3  # their answers, word for word


def test_a_question_in_another_session_has_none_of_them(asked):
    asked("Alpha goats?", session="garden")

    _, request = asked("Bravo goats?", session="rocks")

    assert "Alpha goats?" not in request.prompt
    assert "A hedge, said the model." not in request.prompt


def test_a_question_without_a_session_name_is_not_saved_and_sees_no_session(asked, backend):
    asked("Alpha goats?", session="garden")

    _, request = asked("Bravo goats?")

    assert "Alpha goats?" not in request.prompt
    assert backend.sessions() == ["garden"]
    assert [t["question"] for t in backend.turns("garden")] == ["Alpha goats?"]


def test_a_turn_is_saved_with_its_answer_and_cited_sections(asked, backend):
    answer, _ = asked(GOATS, session="garden")

    [saved] = backend.turns("garden")
    assert saved == {
        "question": GOATS,
        "answer": answer.text,
        "cited_sections": answer.cited_sections,
    }


def test_the_search_for_a_follow_up_includes_the_previous_question(asked):
    def best_score(answer):
        return float(answer.trace[0].detail.split(", ")[0].split("(")[1].rstrip(")"))

    follow_up = "Elaborate further, please."  # says nothing about the book
    alone, _ = asked(follow_up)
    asked(GOATS, session="garden")

    in_session, _ = asked(follow_up, session="garden")

    assert in_session.recalled[0] == "section:2.1.3"
    assert best_score(in_session) > 0.3 > best_score(alone)


# --- Sessions through the commands ------------------------------------------


@pytest.fixture
def run_sessions(command_runner_for):
    return command_runner_for("sessions")


def test_past_sessions_and_what_was_asked_in_them_are_listed(workspace, loaded, run_ask, run_sessions):
    script_answer(workspace, "A hedge.", [])
    run_ask("--session", "garden", GOATS)
    run_ask("--session", "rocks", "What is a lichen?")
    run_ask("--session", "garden", "And the lawns?")

    result = run_sessions()

    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "garden\n"
        f"  1. {GOATS}\n"
        "  2. And the lawns?\n"
        "rocks\n"
        "  1. What is a lichen?\n"
    )


def test_a_session_survives_a_restart_and_a_reload_of_the_knowledge_base(
    workspace, loaded, run_ask, run_sessions, command_runner_for
):
    script_answer(workspace, "A hedge.", [])
    assert run_ask("--session", "garden", GOATS).returncode == 0  # each run is a new process

    assert command_runner_for("load")().returncode == 0
    follow_up = run_ask("--session", "garden", "And the lawns?")

    assert follow_up.returncode == 0, follow_up.stderr
    assert run_sessions().stdout.splitlines()[1:] == [f"  1. {GOATS}", "  2. And the lawns?"]


def test_a_question_without_a_session_name_leaves_no_session(workspace, loaded, run_ask, run_sessions):
    script_answer(workspace, "A hedge.", [])
    assert run_ask(GOATS).returncode == 0

    assert run_sessions().stdout == "no sessions yet\n"


def test_listing_sessions_before_anything_is_loaded_creates_nothing(workspace, run_ask, run_sessions):
    result = run_sessions()

    assert result.returncode == 0, result.stderr
    assert result.stdout == "no sessions yet\n"
    assert not (workspace["data"] / "knowledge.sqlite").exists()


def test_the_evaluation_answers_without_any_session(workspace, asked, monkeypatch):
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages.stage_02_memory import answerer

    asked("Alpha goats?", session="garden")  # a session is waiting in the knowledge base
    monkeypatch.setenv("ARCH_AGENT_DATA", str(workspace["data"]))
    monkeypatch.setenv("ARCH_AGENT_EMBEDDER", "words")
    seen = []

    class Recording(ScriptedResponder):
        def answer(self, model, request):
            seen.append(request)
            return super().answer(model, request)

    answer = answerer(ModelGateway(Recording(workspace["script"])), [])("Bravo goats?")

    assert "Alpha goats?" not in seen[0].prompt
    assert "Earlier in this study session" not in seen[0].prompt
    assert answer.recalled  # it still recalled sections: only the session is left out


def test_a_blank_session_name_is_refused(workspace, loaded, run_ask, run_sessions):
    script_answer(workspace, "never asked", [])

    result = run_ask("--session", " ", GOATS)

    assert result.returncode != 0
    assert "--session needs a name" in result.stderr
    assert run_sessions().stdout == "no sessions yet\n"


# --- How-to notes -----------------------------------------------------------


@pytest.fixture
def with_notes(workspace, loaded, command_runner_for):
    """Two notes written and loaded after the chapters."""
    workspace["notes"].mkdir()
    (workspace["notes"] / "comparing-styles.md").write_text(
        "# Comparing styles\n\nStart with their relations.\n"
    )
    (workspace["notes"] / "short-answers.md").write_text(
        "# Short answers\n\nAnswer in three sentences.\n"
    )
    assert command_runner_for("load")().returncode == 0


def test_every_note_is_in_the_prompt_and_the_trace_names_them(asked, with_notes):
    answer, request = asked(GOATS)

    assert "Start with their relations." in request.system
    assert "Answer in three sentences." in request.system
    assert "Comparing styles" in request.system
    [notes_span] = [span for span in answer.trace if span.kind == "notes"]
    assert notes_span.detail == "note:comparing-styles, note:short-answers"


def test_the_notes_come_to_the_command_too(workspace, with_notes, run_ask):
    script_answer(workspace, "A hedge.", [])

    result = run_ask(GOATS)

    assert "  notes note:comparing-styles, note:short-answers" in result.stdout


def test_with_no_notes_the_agent_still_answers(asked):
    answer, request = asked(GOATS)

    assert answer.text == "A hedge, said the model."
    assert [span for span in answer.trace if span.kind == "notes"] == []
    assert "how-to notes" not in request.system
