"""Stage 2, memory: the question is searched among the loaded passages, the
whole section of each match goes in the prompt (small to big), and the model
answers from those sections.

What changes from Stage 1: the sections come from a search of the knowledge
base, not from a chapter chosen by hand, and the trace gains a recall span
with each section recalled and its score.

    uv run load
    uv run ask "What is a viewtype?"
    uv run ask --session layers "And how does it differ from a style?"
"""

import argparse
from collections.abc import Callable
from typing import cast

from architecture_agent import config
from architecture_agent.answer import Answer, Span, keep_shown, model_span, print_answer
from architecture_agent.embedder import embedder_from_environment
from architecture_agent.gateway import (
    GatewayError,
    ModelGateway,
    Request,
    gateway_from_environment,
)
from architecture_agent.knowledge_base import Item, KnowledgeBackend, KnowledgeError, Turn
from architecture_agent.model import Section
from architecture_agent.sqlite_backend import SqliteBackend
from architecture_agent.stages.stage_01_single_turn import SCHEMA, schema_citing
from architecture_agent.whole_chapter import chapter_prompt

SYSTEM = (
    "You help the owner study the book Documenting Software Architectures: "
    "Views and Beyond. The sections that best match the question follow, each "
    "labelled with its id in square brackets. Answer clearly and briefly from "
    "these sections only, and put the ids of the sections your answer rests on "
    "in cited_sections, exactly as labelled. If the sections do not answer the "
    "question, say so plainly, do not say what the book says from memory, and "
    "leave cited_sections empty."
)


class MemoryNotLoaded(Exception):
    """There is no knowledge base to recall from: `load` has not run."""


def recall(question: str, backend: KnowledgeBackend) -> list[tuple[Section, float]]:
    """The whole section of each passage that matches, each section once,
    with the score of its best passage, closest first."""
    best: dict[str, float] = {}
    for hit in backend.search(question, config.RECALL_PASSAGES):
        best.setdefault(hit["section_id"], hit["score"])  # hits come closest first
    recalled = []
    for section_id, score in best.items():
        section = backend.get(section_id)
        if section is None:
            raise KnowledgeError(f"{section_id} has a passage but is not in the knowledge base")
        recalled.append((cast(Section, section), score))  # a stored section has a Section's fields
    return recalled


def context_card(session: str | None, backend: KnowledgeBackend) -> list[Turn]:
    """What the model sees of a study session: its last few turns, word for
    word. No session name, or a session nobody used, gives an empty card.

    The one place a session becomes context: Stage 6 puts a summary and
    relevant memories behind this same function."""
    if session is None:
        return []
    return backend.turns(session)[-config.CONTEXT_TURNS :]


def notes_prompt(notes: list[Item]) -> str:
    """The owner's how-to notes as text for the system prompt; nothing if there are none.
    At this stage every note goes in; Stage 4 loads a note only when it is chosen."""
    if not notes:
        return ""
    blocks = [f"{note['title']}: {note['text']}" for note in notes]
    return "The owner's how-to notes on how you should work; follow them:\n\n" + "\n\n".join(blocks)


def card_prompt(card: list[Turn]) -> str:
    """The card as text for the prompt; nothing if the card is empty."""
    if not card:
        return ""
    turns = [f"Owner: {turn['question']}\nYou: {turn['answer']}" for turn in card]
    return "Earlier in this study session:\n\n" + "\n\n".join(turns)


def ask(
    question: str,
    gateway: ModelGateway,
    backend: KnowledgeBackend,
    session: str | None = None,
) -> Answer:
    """Answer from the recalled sections. With a session name, the session's
    last turns come along and the turn is saved; without one, nothing is
    remembered."""
    calls_before = len(gateway.calls)
    card = context_card(session, backend)
    # A follow-up such as "how does it differ?" finds nothing on its own.
    search_text = f"{card[-1]['question']} {question}" if card else question
    recalled = recall(search_text, backend)
    sections = [section for section, _ in recalled]
    recall_span = Span(
        "recall", ", ".join(f"{s['id']} ({score:.2f})" for s, score in recalled) or "nothing"
    )
    schema = schema_citing(sections) if sections else SCHEMA
    parts = [card_prompt(card), chapter_prompt(question, sections)]
    prompt = "\n\n".join(part for part in parts if part)
    notes = backend.notes()
    system = "\n\n".join(part for part in (SYSTEM, notes_prompt(notes)) if part)
    output = gateway.ask_json(Request("ask", system, prompt, schema))
    cited, dropped = keep_shown(output["cited_sections"], {s["id"] for s in sections})
    notes_span = [Span("notes", ", ".join(str(n["id"]) for n in notes))] if notes else []
    trace = [recall_span, *notes_span, *(model_span(call) for call in gateway.calls[calls_before:]), *dropped]
    if session is not None:
        backend.save_turn(
            session,
            {"question": question, "answer": output["answer"], "cited_sections": cited},
        )
    return Answer(
        text=output["answer"],
        cited_sections=cited,
        recalled=[s["id"] for s in sections],
        trace=trace,
    )


def open_memory() -> SqliteBackend:
    """The knowledge base `load` made, searched with the embedder it was loaded with."""
    if not config.knowledge_path().exists():
        raise MemoryNotLoaded("the knowledge base is empty: run `load` first")
    return SqliteBackend(config.knowledge_path(), embedder_from_environment())


def answerer(gateway: ModelGateway, chapters: list[str]) -> Callable[[str], Answer]:
    """Stage 2 as the evaluation runs it. What it can recall is whatever `load`
    put in the knowledge base, so the chapters are not used."""
    backend = open_memory()
    return lambda question: ask(question, gateway, backend)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description="Ask a question, answered from the book (Stage 2).")
    parser.add_argument(
        "--session",
        help="name of a study session: its last turns come along, and this turn is saved in it."
        " Without a name nothing is remembered.",
    )
    parser.add_argument("question")
    args = parser.parse_args(argv)
    if args.session is not None and not args.session.strip():
        parser.error("--session needs a name; leave it out to remember nothing")

    try:
        backend = open_memory()
    except MemoryNotLoaded as error:
        raise SystemExit(f"ask: {error}")
    gateway = gateway_from_environment()
    try:
        answer = ask(args.question, gateway, backend, args.session)
    except GatewayError as error:
        # Calls made before the error were still paid for: say so.
        print(gateway.summary())
        raise SystemExit(f"ask: {error}")
    print_answer(answer)
    print(gateway.summary())
