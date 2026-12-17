"""Stage 4, the quiz skill: `quiz ch02` asks a chapter's discussion questions
one at a time, reads the owner's answer, and marks it against the question's
key points, naming the sections to reread when the answer is weak.

The chapter is the fixtures' made-up one (three discussion questions); the
model is the scripted responder. The quiz skill is a made-up file in the
skills folder's `quiz/` subfolder, apart from the skills `ask` can choose.
"""

import json

import pytest
import yaml

QUIZ = "Mark an answer against the key points.\n\nNAME WHAT THE ANSWER GOT AND MISSED."
FIRST = "question:ch02:1"  # "Why would a garden need a hedge if it has no goats?"


@pytest.fixture
def quiz_skill(workspace, monkeypatch):
    monkeypatch.setenv("ARCH_AGENT_SKILLS", str(workspace["skills"]))
    folder = workspace["skills"] / "quiz"
    folder.mkdir(parents=True)
    (folder / "quiz-on-a-chapter.md").write_text(QUIZ)


@pytest.fixture
def key_points(tmp_path, monkeypatch):
    """An evaluation set that knows the first question's key points and sections."""
    path = tmp_path / "questions.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "questions": [
                    {
                        "id": FIRST,
                        "asks": "Why a hedge?",
                        "sections": ["section:2.1.3"],
                        "key_points": ["A hedge marks a boundary.", "It keeps animals out."],
                        "reviewed": True,
                    }
                ]
            }
        )
    )
    monkeypatch.setenv("ARCH_AGENT_EVAL", str(path))
    return path


def script_marking(workspace, verdict="weak", reread=("section:2.1.3",)) -> None:
    script = json.loads(workspace["script"].read_text())
    script["quiz"] = {
        "output": {
            "got": ["It keeps animals out."],
            "missed": ["A hedge marks a boundary."],
            "verdict": verdict,
            "reread": list(reread),
        },
        "input_tokens": 300,
        "output_tokens": 40,
    }
    workspace["script"].write_text(json.dumps(script))


@pytest.fixture
def marked(workspace, backend, quiz_skill, key_points):
    """`marked(answer)`: the marking and the request the model got."""
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.quiz import mark

    class Recording(ScriptedResponder):
        seen = None

        def answer(self, model, request):
            Recording.seen = request
            return super().answer(model, request)

    def run(answer, question_id=FIRST, **script):
        script_marking(workspace, **script)
        question = backend.get(question_id)
        marking = mark(question, answer, ModelGateway(Recording(workspace["script"])), backend)
        return marking, Recording.seen

    return run


def test_the_marking_call_has_the_skill_the_key_points_the_question_and_the_answer(marked):
    _, request = marked("To keep the animals out.")

    assert "NAME WHAT THE ANSWER GOT AND MISSED." in request.system
    assert "A hedge marks a boundary." in request.prompt
    assert "It keeps animals out." in request.prompt
    assert "Why would a garden need a hedge if it has no goats?" in request.prompt
    assert "To keep the animals out." in request.prompt


def test_the_marking_names_what_the_answer_got_and_missed(marked):
    marking, _ = marked("To keep the animals out.")

    assert marking.got == ["It keeps animals out."]
    assert marking.missed == ["A hedge marks a boundary."]


def test_a_weak_answer_names_the_sections_to_reread(marked):
    marking, request = marked("No idea.", verdict="weak")

    assert marking.weak is True
    assert marking.reread == ["section:2.1.3"]
    # The question's sections are shown, and only a shown section can be named.
    assert "[section:2.1.3]" in request.prompt
    assert request.schema["properties"]["reread"]["items"]["enum"] == ["section:2.1.3"]


def test_a_strong_answer_has_nothing_to_reread(marked):
    marking, _ = marked("To mark a boundary and keep animals out.", verdict="strong")

    assert marking.weak is False
    assert marking.reread == []


def test_a_section_the_model_was_not_shown_is_not_named_to_reread(marked):
    marking, _ = marked("No idea.", reread=["section:2.1.3", "section:9.9"])

    assert marking.reread == ["section:2.1.3"]


def test_a_question_without_key_points_is_marked_against_the_sections_the_search_shows(marked):
    # question 2 is not in the evaluation set: the model gets what the search finds.
    marking, request = marked("Seven.", question_id="question:ch02:2", reread=[])

    assert "Key points" not in request.prompt
    assert "How many bushes were planted in 2010." in request.prompt
    assert "[section:" in request.prompt


# --- Through the command -----------------------------------------------------


@pytest.fixture
def quiz(workspace, loaded, command_runner_for, quiz_skill, key_points):
    """`quiz("ch02", stdin="...")`: the real command, the owner typing `stdin`."""
    run = command_runner_for("quiz", ARCH_AGENT_EVAL=str(key_points))
    script_marking(workspace)
    return lambda *args, stdin="": run(*args, stdin=stdin)


def test_the_command_asks_the_questions_one_at_a_time_and_marks_each_answer(quiz):
    result = quiz("ch02", stdin="To keep animals out.\nSeven.\nIt is a plan.\n")

    assert result.returncode == 0, result.stderr
    assert "Question 1 of 3: Why would a garden need a hedge if it has no goats?" in result.stdout
    assert "Question 2 of 3: How many bushes were planted in 2010. Count them twice." in result.stdout
    assert "Question 3 of 3: Draw the garden from above." in result.stdout
    assert result.stdout.count("got: It keeps animals out.") == 3
    assert result.stdout.count("missed: A hedge marks a boundary.") == 3


def test_a_weak_answer_ends_with_the_sections_to_reread(quiz):
    result = quiz("ch02", stdin="No idea.\n\n")

    assert "reread: 2.1.3\n" in result.stdout


def test_a_strong_answer_has_no_reread_line(workspace, quiz):
    script_marking(workspace, verdict="strong")

    result = quiz("ch02", stdin="A boundary that keeps animals out.\n\n")

    assert "reread" not in result.stdout


def test_a_blank_answer_ends_the_quiz(quiz):
    result = quiz("ch02", stdin="Fine.\n\n")

    assert result.returncode == 0, result.stderr
    assert "Question 3 of 3" not in result.stdout
    assert result.stdout.count("got:") == 1


def test_a_chapter_that_is_not_loaded_or_has_no_questions_says_so_and_exits(quiz):
    result = quiz("ch99")

    assert result.returncode == 1
    assert "quiz: ch99 has no discussion questions in the knowledge base" in result.stderr


# --- The quiz skill is loaded for the quiz and nothing else ------------------


def test_the_quiz_skill_is_in_no_other_turns_prompt(workspace, backend, quiz_skill):
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages.stage_04_skills import ask
    from conftest import script_answer

    (workspace["skills"] / "explain-a-style.md").write_text("Explain one style.\n\nWALK THE CARD.")
    script_answer(workspace, "A hedge style.", ["section:2.1.2"])
    script = json.loads(workspace["script"].read_text())
    script["skill"] = {"output": {"skill": "explain-a-style"}, "input_tokens": 100, "output_tokens": 5}
    workspace["script"].write_text(json.dumps(script))

    class Recording(ScriptedResponder):
        seen = []

        def answer(self, model, request):
            Recording.seen.append(request)
            return super().answer(model, request)

    ask("Explain the hedge style", ModelGateway(Recording(workspace["script"])), backend)

    assert {r.task for r in Recording.seen} == {"skill", "ask"}
    for request in Recording.seen:
        everything = request.system + request.prompt + json.dumps(request.schema)
        assert "NAME WHAT THE ANSWER GOT AND MISSED" not in everything
        assert "quiz-on-a-chapter" not in everything


def test_the_committed_quiz_skill_is_a_skill_file_apart_from_the_catalog(monkeypatch):
    from architecture_agent.quiz import quiz_skill
    from architecture_agent.skills import read_skills

    monkeypatch.delenv("ARCH_AGENT_SKILLS", raising=False)

    assert quiz_skill()["name"] == "quiz-on-a-chapter"
    assert "quiz-on-a-chapter" not in [s["name"] for s in read_skills()]
    text = str(quiz_skill()["text"])
    for part in ("got", "missed", "reread", "strong", "weak"):
        assert part in text


def test_a_knowledge_base_that_was_never_loaded_says_so_and_exits(workspace, command_runner_for):
    result = command_runner_for("quiz")("ch02")

    assert result.returncode == 1
    assert "quiz: the knowledge base is empty: run `load` first" in result.stderr
