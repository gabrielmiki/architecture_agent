"""The quiz: the owner is asked a chapter's discussion questions one at a time,
and each answer is marked against the question's key points.

    uv run quiz ch02

The key points and the sections that answer a question come from the
evaluation set (`eval/questions.yaml`) where the question has them; for any
other question the model marks against the sections the search finds. The
quiz skill lives in `skills/quiz/`, one folder below the skills `ask` can
choose from, so its text is loaded for this job and no other.
"""

import argparse
from typing import NamedTuple, cast

import yaml

from architecture_agent import config
from architecture_agent.answer import keep_shown
from architecture_agent.gateway import (
    GatewayError,
    ModelGateway,
    Request,
    gateway_from_environment,
)
from architecture_agent.knowledge_base import Item, KnowledgeBackend
from architecture_agent.model import Section
from architecture_agent.skills import SkillError, read_skill
from architecture_agent.stages.stage_02_memory import MemoryNotLoaded, open_memory, recall
from architecture_agent.whole_chapter import chapter_prompt

QUIZ_SKILL = "quiz-on-a-chapter.md"

SYSTEM = (
    "You mark the owner's answer to a discussion question of a book on software "
    "architecture. Mark it only against the key points and the sections you are "
    "shown, never against what you know from elsewhere."
)

WEAK = "weak"
STRONG = "strong"


class Marking(NamedTuple):
    got: list[str]  # the key points the answer made
    missed: list[str]  # the key points it did not
    weak: bool
    reread: list[str]  # ids of the sections to reread; none unless the answer is weak


def quiz_skill() -> Item:
    return read_skill(config.skills_path() / "quiz" / QUIZ_SKILL)


def eval_entry(question_id: str) -> dict:
    """The evaluation set's entry for the question; empty if it has none."""
    path = config.eval_path()
    if not path.exists():
        return {}
    entries = yaml.safe_load(path.read_text())["questions"]
    return next((entry for entry in entries if entry["id"] == question_id), {})


def marking_schema(sections: list[Section]) -> dict:
    return {
        "type": "object",
        "properties": {
            "got": {"type": "array", "items": {"type": "string"}},
            "missed": {"type": "array", "items": {"type": "string"}},
            "verdict": {"type": "string", "enum": [STRONG, WEAK]},
            "reread": {
                "type": "array",
                "items": {"type": "string", "enum": [s["id"] for s in sections]},
            },
        },
        "required": ["got", "missed", "verdict", "reread"],
        "additionalProperties": False,
    }


def mark(question: Item, answer: str, gateway: ModelGateway, backend: KnowledgeBackend) -> Marking:
    """The owner's answer marked against the question's key points."""
    text = str(question["text"])
    expected = eval_entry(str(question["id"]))
    if expected.get("sections"):
        found = [backend.get(section_id) for section_id in expected["sections"]]
        sections = [cast(Section, s) for s in found if s is not None]
    else:
        sections = [section for section, _ in recall(text, backend)]
    parts = [chapter_prompt(text, sections)]
    if expected.get("key_points"):
        parts.append("Key points:\n" + "\n".join(f"- {point}" for point in expected["key_points"]))
    parts.append(f"The owner's answer: {answer}")
    skill = quiz_skill()
    system = f"{SYSTEM}\n\nSkill: {skill['name']}. Follow it for this marking.\n\n{skill['text']}"
    output = gateway.ask_json(Request("quiz", system, "\n\n".join(parts), marking_schema(sections)))
    weak = output["verdict"] == WEAK
    reread, _ = keep_shown(output["reread"], {s["id"] for s in sections}) if weak else ([], [])
    return Marking(output["got"], output["missed"], weak, reread)


def print_marking(marking: Marking, backend: KnowledgeBackend) -> None:
    for point in marking.got:
        print(f"got: {point}")
    for point in marking.missed:
        print(f"missed: {point}")
    if marking.reread:
        numbers = [str(cast(Section, backend.get(section_id))["number"]) for section_id in marking.reread]
        print(f"reread: {', '.join(numbers)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Be quizzed on a chapter's discussion questions.")
    parser.add_argument("chapter", help="the chapter to be quizzed on, such as ch02")
    args = parser.parse_args()

    try:
        backend = open_memory()
    except MemoryNotLoaded as error:
        raise SystemExit(f"quiz: {error}")
    questions = backend.questions(args.chapter)
    if not questions:
        raise SystemExit(f"quiz: {args.chapter} has no discussion questions in the knowledge base")
    gateway = gateway_from_environment()
    try:
        for position, question in enumerate(questions, start=1):
            print(f"Question {position} of {len(questions)}: {question['text']}")
            try:
                answer = input("your answer (blank to stop): ").strip()
            except EOFError:
                answer = ""
            if not answer:
                break
            print_marking(mark(question, answer, gateway, backend), backend)
            print()
    except (GatewayError, SkillError) as error:
        print(gateway.summary())
        raise SystemExit(f"quiz: {error}")
    print(gateway.summary())
