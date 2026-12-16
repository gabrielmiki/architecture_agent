"""Stage 3, semantic layer: before the search, the question is resolved to
the concepts it names, by canonical name or synonym, and to the style and
viewtype cards it names. The sections that define the concepts come first, then
the cards with their sections, and the search adds its own.

What changes from Stage 2: a `resolve` span in the trace, and a question
worded with the book's own terms (or a synonym of them) reaches the sections
that define them even when no passage is close to it in meaning. A card goes
into the prompt as its fields, each with the section it came from.

    uv run load
    uv run ask --stage 3 "What is a hedgerow?"

Like every stage, this one is a script to read whole and diff against the
one before, so `ask` repeats Stage 2's steps instead of sharing them.
"""

import argparse
import re
from collections.abc import Callable
from typing import cast

from architecture_agent import config
from architecture_agent.answer import Answer, Span, keep_shown, model_span, print_answer
from architecture_agent.gateway import (
    GatewayError,
    ModelGateway,
    Request,
    gateway_from_environment,
)
from architecture_agent.knowledge_base import Item, KnowledgeBackend, KnowledgeError
from architecture_agent.model import Section
from architecture_agent.stages.stage_01_single_turn import SCHEMA, schema_citing
from architecture_agent.stages.stage_02_memory import (
    SYSTEM,
    MemoryNotLoaded,
    card_prompt,
    context_card,
    notes_prompt,
    open_memory,
    recall,
)
from architecture_agent.whole_chapter import chapter_prompt


def words(text: str) -> list[str]:
    """The words of a text, lower case, each without a plural "s", so that
    "Garden Beds" and "garden bed" are the same words."""
    return [word.removesuffix("s") for word in re.findall(r"\w+", text.lower())]


def names_in(question: str, names: list[str]) -> bool:
    """Whether the question says one of these names, whole words in a row."""
    asked = words(question)
    for name in names:
        wanted = words(name)
        if any(asked[i : i + len(wanted)] == wanted for i in range(len(asked))):
            return True
    return False


def named_concepts(question: str, concepts: list[Item]) -> list[Item]:
    """The concepts the question names, by canonical name or synonym, in the
    order the concepts come."""
    named = []
    for concept in concepts:
        definitions = cast(list[dict], concept["definitions"])
        names = [str(concept["name"])] + [s for d in definitions for s in d["synonyms"]]
        if names_in(question, names):
            named.append(concept)
    return named


def concept_sections(concept: Item) -> list[str]:
    """The ids of the sections that define a concept, in every chapter that does."""
    definitions = cast(list[dict], concept["definitions"])
    return list(dict.fromkeys(s for d in definitions for s in d["sections"]))


def named_cards(question: str, cards: list[Item]) -> list[Item]:
    """The cards the question names. A card is named by its name, or by its
    name without the last word: "layered" names the Layered Style."""
    named = []
    for card in cards:
        name = str(card["name"])
        names = [name, name.rsplit(None, 1)[0]] if " " in name.strip() else [name]
        if names_in(question, names):
            named.append(card)
    return named


def card_sections(card: Item) -> list[str]:
    """The ids of a card's sections: its own, then those its fields came from."""
    fields = cast(dict[str, dict], card.get("fields", {}))
    return list(dict.fromkeys([str(card["section_id"]), *(f["section_id"] for f in fields.values())]))


def add_defining_sections(
    resolved: list[tuple[str, list[str]]],
    backend: KnowledgeBackend,
    kept: dict[str, Section],
    limit: int | None,
) -> list[str]:
    """Add the sections of the resolved items to `kept`, each once, until it
    holds `limit` of them (no limit if None). Returns, for each item, a line
    saying which sections it added."""
    lines = []
    for item_id, section_ids in resolved:
        added = []
        for section_id in section_ids:
            if section_id in kept or (limit is not None and len(kept) >= limit):
                continue
            section = backend.get(section_id)
            if section is None:
                raise KnowledgeError(f"{item_id} names {section_id}, which is not in the knowledge base")
            kept[section_id] = cast(Section, section)
            added.append(section_id)
        lines.append(f"{item_id} ({', '.join(added) or 'nothing added'})")
    return lines


def concepts_prompt(concepts: list[Item], shown: set[str]) -> str:
    """The concepts as text for the prompt, one labelled block each, with the
    definition of every chapter that defines it; nothing if there are none.
    A definition names its section only if that section is shown, so the model
    is never pointed at one it cannot cite."""
    blocks = []
    for concept in concepts:
        definitions = cast(list[dict], concept["definitions"])
        lines = [
            f"{d['chapter']}: {d['definition']['text']}"
            + (f" [{d['definition']['section_id']}]" if d["definition"]["section_id"] in shown else "")
            for d in definitions
        ]
        blocks.append("\n".join([f"Concept: {concept['name']} ({concept['id']})", *lines]))
    return "\n\n".join(blocks)


def book_cards_prompt(cards: list[Item]) -> str:
    """The cards as text for the prompt: one block each, labelled with its kind,
    its fields each with the section it came from; nothing if there are no cards."""
    blocks = []
    for card in cards:
        kind = "Style card" if str(card["id"]).startswith("style:") else "Viewtype card"
        fields = cast(dict[str, dict], card.get("fields", {}))
        lines = [f"{name}: {field['text']} [{field['section_id']}]" for name, field in fields.items()]
        blocks.append("\n".join([f"{kind}: {card['name']} ({card['id']})", *lines]))
    return "\n\n".join(blocks)


def ask(
    question: str,
    gateway: ModelGateway,
    backend: KnowledgeBackend,
    session: str | None = None,
) -> Answer:
    """Answer from the sections that define the concepts and cards the question
    names, then the sections the search recalls. Sessions and notes work as in Stage 2."""
    calls_before = len(gateway.calls)
    card = context_card(session, backend)
    search_text = f"{card[-1]['question']} {question}" if card else question
    defining: dict[str, Section] = {}
    book_concepts = named_concepts(search_text, backend.concepts())
    added_lines = add_defining_sections(
        [(str(c["id"]), concept_sections(c)) for c in book_concepts],
        backend,
        defining,
        config.RESOLVED_SECTIONS,
    )
    # A card's fields cite its sections, so they all come with it, past the cap.
    book_cards = named_cards(search_text, backend.cards())
    added_lines += add_defining_sections(
        [(str(c["id"]), card_sections(c)) for c in book_cards], backend, defining, None
    )
    resolve_span = [Span("resolve", "; ".join(added_lines))] if added_lines else []
    recalled = recall(search_text, backend)
    searched = [(s, score) for s, score in recalled if s["id"] not in defining]
    sections = [*defining.values(), *(section for section, _ in searched)]
    recall_span = Span(
        "recall", ", ".join(f"{s['id']} ({score:.2f})" for s, score in recalled) or "nothing"
    )
    schema = schema_citing(sections) if sections else SCHEMA
    parts = [
        card_prompt(card),
        concepts_prompt(book_concepts, {s['id'] for s in sections}),
        book_cards_prompt(book_cards),
        chapter_prompt(question, sections),
    ]
    prompt = "\n\n".join(part for part in parts if part)
    notes = backend.notes()
    system = "\n\n".join(part for part in (SYSTEM, notes_prompt(notes)) if part)
    output = gateway.ask_json(Request("ask", system, prompt, schema))
    cited, dropped = keep_shown(output["cited_sections"], {s["id"] for s in sections})
    notes_span = [Span("notes", ", ".join(str(n["id"]) for n in notes))] if notes else []
    trace = [
        *resolve_span,
        recall_span,
        *notes_span,
        *(model_span(call) for call in gateway.calls[calls_before:]),
        *dropped,
    ]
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


def answerer(gateway: ModelGateway, chapters: list[str]) -> Callable[[str], Answer]:
    """Stage 3 as the evaluation runs it: no session, and what it can recall
    is whatever `load` put in the knowledge base."""
    backend = open_memory()
    return lambda question: ask(question, gateway, backend)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description="Ask a question, answered from the book (Stage 3).")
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
        print(gateway.summary())
        raise SystemExit(f"ask: {error}")
    print_answer(answer)
    print(gateway.summary())
