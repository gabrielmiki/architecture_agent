"""Stage 1, single turn: the model answers with no knowledge base, or with
a whole chapter in the prompt.

Alone, the model has no part of the book in front of it, so it cannot cite
the book's sections: this is the baseline every later stage is measured
against. With `--chapter`, every section of the chapter is in the prompt,
labelled with its id, and the printed tokens show what that costs.

    uv run ask "What is a viewtype?"
    uv run ask --chapter ch02 "What is a viewtype?"
"""

import argparse
import json
from collections.abc import Callable

from architecture_agent.answer import Answer, Span, model_span, print_answer
from architecture_agent.catalogue import ChapterError
from architecture_agent.gateway import (
    GatewayError,
    ModelGateway,
    Request,
    gateway_from_environment,
)
from architecture_agent.model import Section
from architecture_agent.whole_chapter import (
    ChapterNotReady,
    chapter_prompt,
    load_chapter_sections,
)

SYSTEM = (
    "You help the owner study the book Documenting Software Architectures: "
    "Views and Beyond. Answer from what you know of software architecture, "
    "clearly and briefly. You have no part of the book in front of you, so "
    "you cannot cite its sections: leave cited_sections empty."
)
SYSTEM_WITH_CHAPTER = (
    "You help the owner study the book Documenting Software Architectures: "
    "Views and Beyond. The sections of one chapter follow, each labelled "
    "with its id in square brackets. Answer clearly and briefly, and put "
    "the ids of the sections your answer rests on in cited_sections, "
    "exactly as labelled."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "cited_sections": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answer", "cited_sections"],
    "additionalProperties": False,
}


def schema_citing(sections: list[Section]) -> dict:
    """SCHEMA, with cited_sections limited to the ids the model was shown. Told
    only in words, the model wrote "2.1.5" for "section:2.1.5" and every
    citation was dropped."""
    schema = json.loads(json.dumps(SCHEMA))
    schema["properties"]["cited_sections"]["items"] = {
        "type": "string",
        "enum": [s["id"] for s in sections],
    }
    return schema


def ask(
    question: str, gateway: ModelGateway, sections: list[Section] | None = None
) -> Answer:
    """With `sections`, the whole chapter goes in the prompt; without, the
    model answers alone."""
    calls_before = len(gateway.calls)
    if sections is None:
        request = Request("ask", SYSTEM, question, SCHEMA)
    else:
        request = Request(
            "ask",
            SYSTEM_WITH_CHAPTER,
            chapter_prompt(question, sections),
            schema_citing(sections),
        )
    output = gateway.ask_json(request)
    turn_calls = gateway.calls[calls_before:]
    # Only a section the model was shown can be cited. Without a chapter it
    # was shown none, so any id it names is made up.
    shown_sections = {s["id"] for s in sections or []}
    cited = [s for s in output["cited_sections"] if s in shown_sections]
    trace = [model_span(call) for call in turn_calls]
    for named in output["cited_sections"]:
        if named not in shown_sections:
            trace.append(Span("dropped", f"{named} is not a section it was shown"))
    return Answer(text=output["answer"], cited_sections=cited, recalled=[], trace=trace)


def answerer(gateway: ModelGateway, chapters: list[str]) -> Callable[[str], Answer]:
    """Stage 1 as the evaluation runs it: every section of these chapters in
    each question's prompt."""
    sections = [s for chapter in chapters for s in load_chapter_sections(chapter)]
    return lambda question: ask(question, gateway, sections)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the model one question (Stage 1).")
    parser.add_argument("question")
    parser.add_argument("--chapter", help="put this whole chapter in the prompt, e.g. ch02")
    args = parser.parse_args()

    try:
        sections = load_chapter_sections(args.chapter) if args.chapter else None
    except (ChapterError, ChapterNotReady) as error:
        raise SystemExit(f"ask: {error}")
    gateway = gateway_from_environment()
    try:
        answer = ask(args.question, gateway, sections)
    except GatewayError as error:
        # Calls made before the error were still paid for: say so.
        print(gateway.summary())
        raise SystemExit(f"ask: {error}")
    print_answer(answer)
    print(gateway.summary())
