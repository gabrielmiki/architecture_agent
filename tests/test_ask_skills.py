"""Stage 4, skills: before answering, the model chooses a skill from a catalog
of names and descriptions, and only the chosen skill's text goes in the
answering prompt. Choosing none is the Stage 3 turn.

The skills are two made-up files; the knowledge base is the fixtures'
made-up chapters, the model the scripted responder.
"""

import json

import pytest

from conftest import script_answer

EXPLAIN = "Explain one style by its card.\n\nWALK THE CARD FIELDS IN ORDER."
COMPARE = "Compare two styles side by side.\n\nPUT THEM SIDE BY SIDE."


@pytest.fixture
def skills_folder(tmp_path, monkeypatch):
    folder = tmp_path / "skills"
    folder.mkdir()
    (folder / "explain-a-style.md").write_text(EXPLAIN)
    (folder / "compare-styles.md").write_text(COMPARE)
    monkeypatch.setenv("ARCH_AGENT_SKILLS", str(folder))
    return folder


def script_choice(workspace, chosen: str) -> None:
    script = json.loads(workspace["script"].read_text())
    script["skill"] = {"output": {"skill": chosen}, "input_tokens": 100, "output_tokens": 5}
    workspace["script"].write_text(json.dumps(script))


@pytest.fixture
def asked(workspace, backend, skills_folder):
    """`ask(question)` of Stage 4: the answer and the requests the model got, by task."""
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages.stage_04_skills import ask

    class RecordingResponder(ScriptedResponder):
        def __init__(self, script):
            super().__init__(script)
            self.seen = {}

        def answer(self, model, request):
            self.seen[request.task] = request
            return super().answer(model, request)

    def run(question, chosen="explain-a-style", cited=("section:2.1.2",)):
        script_answer(workspace, "A hedge style.", list(cited))
        script_choice(workspace, chosen)
        responder = RecordingResponder(workspace["script"])
        answer = ask(question, ModelGateway(responder), backend)
        return answer, responder.seen

    return run


def skill_span(answer) -> str:
    [span] = [span for span in answer.trace if span.kind == "skill"]
    return span.detail


def test_the_choosing_call_sees_the_catalog_and_not_the_skills_text(asked):
    _, seen = asked("Explain the hedge style")

    choosing = seen["skill"]
    assert "explain-a-style: Explain one style by its card." in choosing.prompt
    assert "compare-styles: Compare two styles side by side." in choosing.prompt
    assert "Explain the hedge style" in choosing.prompt
    assert "WALK THE CARD FIELDS" not in choosing.prompt + choosing.system
    assert choosing.schema["properties"]["skill"]["enum"] == [
        "compare-styles", "explain-a-style", "none"
    ]


def test_only_the_chosen_skills_text_goes_in_the_answering_call(asked):
    answer, seen = asked("Explain the hedge style")

    answering = seen["ask"]
    assert "WALK THE CARD FIELDS IN ORDER." in answering.system
    assert "PUT THEM SIDE BY SIDE" not in answering.system + answering.prompt
    assert answer.cited_sections == ["section:2.1.2"]


def test_the_style_card_and_its_sections_reach_the_skill_as_in_stage_3(asked):
    answer, seen = asked("Explain the hedge style")

    assert "Style card: Hedge Style (style:2.1)" in seen["ask"].prompt
    assert "purpose: Keeping goats out. [section:2.1.3]" in seen["ask"].prompt
    allowed = seen["ask"].schema["properties"]["cited_sections"]["items"]["enum"]
    assert allowed == answer.recalled


def test_a_section_the_model_was_not_shown_is_not_cited_even_under_a_skill(asked):
    answer, _ = asked("Explain the hedge style", cited=["section:2.1.2", "section:9.9"])

    assert answer.cited_sections == ["section:2.1.2"]
    assert [s.kind for s in answer.trace].count("dropped") == 1


def test_the_skill_span_shows_what_was_chosen_and_the_tokens_saved(asked):
    answer, _ = asked("Explain the hedge style")

    detail = skill_span(answer)
    assert detail.startswith("explain-a-style (")
    for part in ("catalog ~", "skill ~", "all skills ~", "saved ~"):
        assert part in detail


def test_choosing_no_skill_is_the_stage_3_turn(workspace, backend, asked):
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages import stage_03_semantic_layer

    question = "What keeps the goats out?"
    answer, seen = asked(question, chosen="none")  # leaves its script in place
    stage_3 = stage_03_semantic_layer.ask(
        question, ModelGateway(ScriptedResponder(workspace["script"])), backend
    )

    assert answer.recalled == stage_3.recalled
    assert answer.cited_sections == stage_3.cited_sections
    assert seen["ask"].system == stage_3_system(workspace, backend, question)
    assert skill_span(answer).startswith("none (")
    # Stage 4 only adds the skill span and the choosing call's model span.
    kinds = [s.kind for s in answer.trace if s.kind != "skill"]
    kinds.remove("model")
    assert kinds == [s.kind for s in stage_3.trace]


def stage_3_system(workspace, backend, question) -> str:
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages import stage_03_semantic_layer

    class Recorder(ScriptedResponder):
        system = ""

        def answer(self, model, request):
            Recorder.system = request.system
            return super().answer(model, request)

    stage_03_semantic_layer.ask(question, ModelGateway(Recorder(workspace["script"])), backend)
    return Recorder.system


def test_a_name_the_model_was_not_offered_is_dropped_and_no_skill_is_used(asked):
    answer, seen = asked("Explain the hedge style", chosen="invented-skill")

    assert "WALK THE CARD FIELDS" not in seen["ask"].system
    assert any(s.kind == "dropped" and "invented-skill" in s.detail for s in answer.trace)


def test_with_no_skills_there_is_no_choosing_call_and_the_turn_is_stage_3(
    workspace, backend, tmp_path, monkeypatch
):
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages.stage_04_skills import ask

    monkeypatch.setenv("ARCH_AGENT_SKILLS", str(tmp_path / "none"))
    script_answer(workspace, "A hedge.", [])
    gateway = ModelGateway(ScriptedResponder(workspace["script"]))

    answer = ask("What keeps the goats out?", gateway, backend)

    assert [call.task for call in gateway.calls] == ["ask"]
    assert [s.kind for s in answer.trace if s.kind == "skill"] == []


def test_the_cost_of_choosing_is_in_the_trace_beside_the_answering_call(asked):
    answer, _ = asked("Explain the hedge style")

    assert [s.kind for s in answer.trace].count("model") == 2


# --- Through the commands ----------------------------------------------------


def test_the_newest_stage_is_stage_4_and_the_command_shows_the_skill(
    workspace, loaded, command_runner_for, skills_folder
):
    script_answer(workspace, "A hedge style.", ["section:2.1.2"])
    script_choice(workspace, "explain-a-style")

    result = command_runner_for("ask", ARCH_AGENT_SKILLS=str(skills_folder))(
        "Tell me about the hedge style"
    )

    assert result.returncode == 0, result.stderr
    assert "  skill explain-a-style (catalog ~" in result.stdout
    assert "model calls: 2" in result.stdout
    assert "cited sections: section:2.1.2" in result.stdout


def test_stage_4_is_scored_and_compared_with_stage_3(
    workspace, loaded, command_runner_for, skills_folder, tmp_path
):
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
    script_choice(workspace, "none")
    evaluate = command_runner_for(
        "evaluate", ARCH_AGENT_EVAL=str(questions), ARCH_AGENT_SKILLS=str(skills_folder)
    )
    assert evaluate("stage_03").returncode == 0

    result = evaluate("stage_04")

    assert result.returncode == 0, result.stderr
    assert "against stage_03: recall" in result.stdout
    assert json.loads((workspace["data"] / "evaluation" / "stage_04.json").read_text())["recall"] == 1.0


def test_a_follow_up_is_chosen_for_with_the_last_question_before_it(workspace, backend, skills_folder):
    from architecture_agent.gateway import ModelGateway, ScriptedResponder
    from architecture_agent.stages.stage_04_skills import ask

    script_answer(workspace, "A hedge style.", [])
    script_choice(workspace, "none")
    backend.save_turn("s", {"question": "Explain the hedge style", "answer": "x", "cited_sections": []})
    gateway = ModelGateway(ScriptedResponder(workspace["script"]))
    seen = []
    original = gateway.responder.answer
    gateway.responder.answer = lambda model, request: (seen.append(request), original(model, request))[1]

    ask("And its purpose?", gateway, backend, "s")

    [choosing] = [r for r in seen if r.task == "skill"]
    assert "Explain the hedge style And its purpose?" in choosing.prompt


def test_a_question_naming_two_things_loads_the_compare_skill_and_both_sides_are_citable(asked):
    answer, seen = asked(
        "Compare the hedge style with garden views", chosen="compare-styles", cited=["section:2.1.3", "section:2.5.2"]
    )

    answering = seen["ask"]
    assert "PUT THEM SIDE BY SIDE." in answering.system
    assert "WALK THE CARD FIELDS" not in answering.system + answering.prompt
    assert skill_span(answer).startswith("compare-styles (")
    # Each side keeps its own label and its own fields.
    assert "Style card: Hedge Style (style:2.1)" in answering.prompt
    assert "Viewtype card: Garden Views (viewtype:module)" in answering.prompt
    assert "purpose: Keeping goats out. [section:2.1.3]" in answering.prompt
    assert "relation_to_other_views: Shares a sheet with hedge views. [section:2.5.5]" in answering.prompt
    # Both sides' sections are shown, so both can be cited.
    allowed = answering.schema["properties"]["cited_sections"]["items"]["enum"]
    assert {"section:2.1.3", "section:2.5.2", "section:2.5.5"} <= set(allowed)
    assert answer.cited_sections == ["section:2.1.3", "section:2.5.2"]
