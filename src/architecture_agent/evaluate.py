"""The evaluation runner: every question of the evaluation set goes through a
stage, and the sections the stage cited are scored against the sections the
question expects.

    uv run evaluate stage_01

Each question gets two scores, both between 0 and 1:
- recall: of the expected sections, the share that were cited;
- precision: of the cited sections, the share that were expected.
A question with nothing cited scores 0 for both: it found nothing. The run's
score is the average over its questions.

The results are saved per stage in `data/evaluation/<stage>.json`, and the run
prints how they compare with the stage before. Questions are answered with the
stage's normal model; the key points are not scored yet (that needs a judge
model). Runs against real models are made on purpose: the tests use a script.
"""

import argparse
import json
from collections.abc import Callable
from typing import NamedTuple

import yaml

from architecture_agent import config
from architecture_agent.answer import Answer
from architecture_agent.catalogue import ChapterError, chapter_of_section
from architecture_agent.gateway import (
    GatewayError,
    ModelGateway,
    gateway_from_environment,
)
from architecture_agent.skills import SkillError
from architecture_agent.stages import (
    stage_01_single_turn,
    stage_02_memory,
    stage_03_semantic_layer,
    stage_04_skills,
)
from architecture_agent.whole_chapter import ChapterNotReady

# The stages the runner can score: each builds, from the gateway and the
# chapters the questions are about, the function that answers a question.
STAGES: dict[str, Callable[[ModelGateway, list[str]], Callable[[str], Answer]]] = {
    "stage_01": stage_01_single_turn.answerer,
    "stage_02": stage_02_memory.answerer,
    "stage_03": stage_03_semantic_layer.answerer,
    "stage_04": stage_04_skills.answerer,
}


class Question(NamedTuple):
    id: str
    asks: str
    sections: list[str]  # the sections that hold the answer


class Score(NamedTuple):
    question: str
    expected: list[str]
    cited: list[str]
    recall: float
    precision: float


def load_questions() -> list[Question]:
    """The evaluation set. Refuses a question the owner has not reviewed."""
    entries = yaml.safe_load(config.eval_path().read_text())["questions"]
    unreviewed = [e["id"] for e in entries if not e.get("reviewed")]
    if unreviewed:
        raise SystemExit(f"evaluate: not reviewed: {', '.join(unreviewed)}")
    empty = [e["id"] for e in entries if not e["sections"]]
    if empty:
        raise SystemExit(f"evaluate: no expected sections: {', '.join(empty)}")
    return [Question(e["id"], e["asks"], e["sections"]) for e in entries]


def score(question: Question, answer: Answer) -> Score:
    expected = set(question.sections)
    cited = set(answer.cited_sections)  # a section cited twice counts once
    hits = len(expected & cited)
    return Score(
        question.id,
        sorted(expected),
        sorted(cited),
        recall=hits / len(expected),
        precision=hits / len(cited) if cited else 0.0,
    )


def average(scores: list[Score], measure: str) -> float:
    return sum(getattr(s, measure) for s in scores) / len(scores)


def chapters_of(questions: list[Question]) -> list[str]:
    """The chapters the expected sections are in, in the catalogue's order."""
    found = {chapter_of_section(s) for q in questions for s in q.sections}
    return sorted(found)


def stage_before(stage: str) -> dict | None:
    """The saved results of the latest stage before this one, if any."""
    earlier = sorted(
        path
        for path in config.results_path().glob("stage_*.json")
        if path.stem < stage
    )
    return json.loads(earlier[-1].read_text()) if earlier else None


def save(stage: str, scores: list[Score], gateway: ModelGateway) -> None:
    results = {
        "stage": stage,
        "model": gateway.model,
        "cost": gateway.total_cost(),
        "recall": average(scores, "recall"),
        "precision": average(scores, "precision"),
        "questions": [s._asdict() for s in scores],
    }
    config.results_path().mkdir(parents=True, exist_ok=True)
    (config.results_path() / f"{stage}.json").write_text(json.dumps(results, indent=2))


def format_change(now: float, before: float) -> str:
    return f"{before:.2f} -> {now:.2f} ({now - before:+.2f})"


def print_report(stage: str, scores: list[Score], before: dict | None) -> None:
    for s in scores:
        print(f"{s.question}  recall {s.recall:.2f}, precision {s.precision:.2f}")
    recall, precision = average(scores, "recall"), average(scores, "precision")
    print()
    print(f"{stage}: recall {recall:.2f}, precision {precision:.2f} over {len(scores)} questions")
    if before is None:
        print("no earlier stage to compare with")
    else:
        print(
            f"against {before['stage']}: recall {format_change(recall, before['recall'])}, "
            f"precision {format_change(precision, before['precision'])}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Score a stage on the evaluation set.")
    parser.add_argument("stage", choices=STAGES)
    args = parser.parse_args()

    questions = load_questions()
    gateway = gateway_from_environment()
    try:
        answer_question = STAGES[args.stage](gateway, chapters_of(questions))
    except (ChapterError, ChapterNotReady, stage_02_memory.MemoryNotLoaded) as error:
        raise SystemExit(f"evaluate: {error}")
    try:
        scores = [score(q, answer_question(q.asks)) for q in questions]
    except (GatewayError, SkillError) as error:
        # Nothing is saved from a run that did not finish, but its calls were paid for.
        print(gateway.summary())
        raise SystemExit(f"evaluate: {error}")

    before = stage_before(args.stage)
    save(args.stage, scores, gateway)
    print_report(args.stage, scores, before)
    print(gateway.summary())
