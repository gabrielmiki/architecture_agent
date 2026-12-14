"""`evaluate`: runs every question of the evaluation set through a stage and
scores the sections it cited against the sections expected.

The model is the scripted responder: it gives the same citations to every
question, so the score is known in advance. The evaluation set is a made-up
one of three questions, about the fixture's chapters.
"""

import json

import pytest
import yaml

from conftest import approve_everything, script_answer

# The scripted model always cites these two sections of Chapter 2.
CITED = ["section:2.1.1", "section:2.1.2"]

QUESTIONS = {
    "questions": [
        # one of two expected sections cited, one of two cited expected
        {"id": "own:1", "asks": "a", "sections": ["section:2.1.1", "section:2.1.3"], "reviewed": True},
        # both expected cited, both cited expected
        {"id": "own:2", "asks": "b", "sections": ["section:2.1.1", "section:2.1.2"], "reviewed": True},
        # none expected cited: needs Chapter 1 in the prompt too
        {"id": "own:3", "asks": "c", "sections": ["section:1.1"], "reviewed": True},
    ]
}


@pytest.fixture
def evaluation(workspace, run_ingest, run_review, monkeypatch, command_runner_for):
    """Both chapters ingested and approved, the evaluation set written, and
    the scripted model citing CITED."""
    assert run_ingest("ch02").returncode == 0
    assert run_ingest("ch01").returncode == 0
    approve_everything(workspace, run_review, "ch02")
    approve_everything(workspace, run_review, "ch01")
    questions = workspace["data"].parent / "questions.yaml"
    questions.write_text(yaml.safe_dump(QUESTIONS))
    script_answer(workspace, "An answer.", CITED)
    return command_runner_for("evaluate", ARCH_AGENT_EVAL=str(questions)), questions


def test_a_scripted_run_gives_a_known_score(evaluation):
    run_evaluate, _ = evaluation

    result = run_evaluate("stage_01")

    assert result.returncode == 0, result.stderr
    # recall: (1/2 + 2/2 + 0/1) / 3; precision: (1/2 + 2/2 + 0/2) / 3
    assert "recall 0.50, precision 0.50 over 3 questions" in result.stdout
    assert "own:2  recall 1.00, precision 1.00" in result.stdout


def test_the_cost_of_the_run_is_printed(evaluation):
    run_evaluate, _ = evaluation

    result = run_evaluate("stage_01")

    # three questions, 900 input and 120 output tokens each, at Sonnet's price
    assert "model calls: 3, $0.0090 (2700 input tokens, 360 output tokens)" in result.stdout


def test_results_are_saved_for_the_stage(workspace, evaluation):
    run_evaluate, _ = evaluation

    run_evaluate("stage_01")

    saved = json.loads((workspace["data"] / "evaluation" / "stage_01.json").read_text())
    assert saved["recall"] == 0.5
    assert saved["precision"] == 0.5
    assert [q["question"] for q in saved["questions"]] == ["own:1", "own:2", "own:3"]
    assert saved["questions"][0]["cited"] == CITED


def test_the_comparison_with_the_stage_before_is_printed(workspace, evaluation):
    run_evaluate, _ = evaluation
    before = workspace["data"] / "evaluation"
    before.mkdir(parents=True)
    (before / "stage_00.json").write_text(
        json.dumps({"stage": "stage_00", "recall": 0.25, "precision": 0.75, "questions": []})
    )

    result = run_evaluate("stage_01")

    assert "against stage_00: recall 0.25 -> 0.50 (+0.25), precision 0.75 -> 0.50 (-0.25)" in result.stdout


def test_the_first_stage_has_nothing_to_compare_with(evaluation):
    run_evaluate, _ = evaluation

    result = run_evaluate("stage_01")

    assert "no earlier stage to compare with" in result.stdout


def test_no_citation_scores_zero(workspace, evaluation):
    run_evaluate, _ = evaluation
    script_answer(workspace, "An answer.", [])

    result = run_evaluate("stage_01")

    assert "recall 0.00, precision 0.00 over 3 questions" in result.stdout


def test_a_question_not_reviewed_is_refused(evaluation):
    run_evaluate, questions = evaluation
    unreviewed = json.loads(json.dumps(QUESTIONS))
    unreviewed["questions"][1]["reviewed"] = False
    questions.write_text(yaml.safe_dump(unreviewed))

    result = run_evaluate("stage_01")

    assert result.returncode != 0
    assert "own:2" in result.stderr
    assert "not reviewed" in result.stderr


def test_a_chapter_not_ingested_is_refused(workspace, run_ingest, run_review, command_runner_for):
    run_ingest("ch02")
    approve_everything(workspace, run_review, "ch02")  # Chapter 1 is not ingested
    questions = workspace["data"].parent / "questions.yaml"
    questions.write_text(yaml.safe_dump(QUESTIONS))

    result = command_runner_for("evaluate", ARCH_AGENT_EVAL=str(questions))("stage_01")

    assert result.returncode != 0
    assert "not ingested" in result.stderr


def test_an_unknown_stage_is_refused(evaluation):
    run_evaluate, _ = evaluation

    result = run_evaluate("stage_99")

    assert result.returncode != 0


# --- Stage 2: the sections come from a search of the loaded knowledge base ---

# Shares its words with sections 2.1.1 and 2.1.2, so both are recalled.
HEDGE_QUESTION = "A hedge is a row of bushes. Its elements are bushes, planted in a row."


@pytest.fixture
def memory_evaluation(workspace, evaluation, command_runner_for):
    """The same evaluation as above, with the knowledge base loaded, and
    questions that find the sections the scripted model cites."""
    run_evaluate, questions = evaluation
    asking = json.loads(json.dumps(QUESTIONS))
    for question in asking["questions"]:
        question["asks"] = HEDGE_QUESTION
    questions.write_text(yaml.safe_dump(asking))
    assert command_runner_for("load")().returncode == 0
    return run_evaluate


def test_stage_2_scores_the_sections_it_recalled_and_cited(memory_evaluation):
    result = memory_evaluation("stage_02")

    assert result.returncode == 0, result.stderr
    # the scores of stage_01's run above, as the scripted model cites the same sections
    assert "recall 0.50, precision 0.50 over 3 questions" in result.stdout
    assert "own:2  recall 1.00, precision 1.00" in result.stdout


def test_stage_2_is_compared_with_stage_1(workspace, memory_evaluation):
    script_answer(workspace, "An answer.", [])  # Stage 1 cites nothing
    assert memory_evaluation("stage_01").returncode == 0
    script_answer(workspace, "An answer.", CITED)

    result = memory_evaluation("stage_02")

    assert "against stage_01: recall 0.00 -> 0.50 (+0.50), precision 0.00 -> 0.50 (+0.50)" in result.stdout
    assert (workspace["data"] / "evaluation" / "stage_01.json").exists()  # still there


def test_stage_2_cites_nothing_a_question_did_not_recall(workspace, memory_evaluation):
    script_answer(workspace, "An answer.", ["section:1.2"])  # the lawns: recalled by no question

    result = memory_evaluation("stage_02")

    assert "recall 0.00, precision 0.00 over 3 questions" in result.stdout


def test_stage_2_without_a_loaded_knowledge_base_says_to_load(evaluation):
    run_evaluate, _ = evaluation

    result = run_evaluate("stage_02")

    assert result.returncode != 0
    assert "run `load` first" in result.stderr


def test_an_evaluation_run_leaves_the_study_sessions_unchanged_and_unused(
    workspace, memory_evaluation, command_runner_for
):
    ask = command_runner_for("ask")
    sessions = command_runner_for("sessions")
    assert ask("--session", "garden", "Does the garden need a hedge?").returncode == 0
    before = sessions().stdout

    result = memory_evaluation("stage_02")

    assert result.returncode == 0, result.stderr
    assert sessions().stdout == before
    assert "no sessions yet" not in before
