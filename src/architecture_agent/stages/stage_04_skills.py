"""Stage 4, skills: before answering, the model chooses a skill, or none, from
a catalog of each skill's name and description. Only the chosen skill's full
text goes in the answering call (progressive disclosure), and the trace says
how many tokens that saved against loading every skill in full.

What changes from Stage 3: one extra model call per turn, and a `skill` span
in the trace. Choosing no skill is the Stage 3 turn.

    uv run load
    uv run ask --stage 4 "Explain the layered style"

Like every stage, this one is a script to read whole and diff against the
one before, so `ask` repeats Stage 3's steps instead of sharing them.
"""

import argparse
from collections.abc import Callable

from architecture_agent import config
from architecture_agent.answer import Answer, Span, keep_shown, model_span, print_answer
from architecture_agent.gateway import (
    GatewayError,
    ModelGateway,
    Request,
    gateway_from_environment,
)
from architecture_agent.knowledge_base import Item, KnowledgeBackend
from architecture_agent.model import Section
from architecture_agent.skills import SkillError, read_skills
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
from architecture_agent.stages.stage_03_semantic_layer import (
    add_defining_sections,
    book_cards_prompt,
    card_sections,
    concept_sections,
    concepts_prompt,
    named_cards,
    named_concepts,
)
from architecture_agent.whole_chapter import chapter_prompt

NO_SKILL = "none"

CHOOSING_SYSTEM = (
    "You choose which skill, if any, should be used to answer the owner's "
    "question about a book on software architecture. Each skill below has a "
    "name and a one-line description. Choose a skill only when its description "
    f"fits the question. Otherwise answer {NO_SKILL!r}."
)


def estimate_tokens(text: str) -> int:
    """About four characters to a token: close enough to show what a skill costs."""
    return (len(text) + 3) // 4


def catalog(skills: list[Item]) -> str:
    """One line per skill: its name and description."""
    return "Skills:\n" + "\n".join(f"- {skill['name']}: {skill['description']}" for skill in skills)


def catalog_prompt(question: str, skills: list[Item]) -> str:
    """The choosing call's prompt: the catalog, then the question."""
    return f"{catalog(skills)}\n\nQuestion: {question}"


def choice_schema(skills: list[Item]) -> dict:
    names = [str(skill["name"]) for skill in skills] + [NO_SKILL]
    return {
        "type": "object",
        "properties": {"skill": {"type": "string", "enum": names}},
        "required": ["skill"],
        "additionalProperties": False,
    }


def choose_skill(
    question: str, skills: list[Item], gateway: ModelGateway
) -> tuple[Item | None, list[Span]]:
    """The skill the model chooses, or None, and the spans saying so: a
    `skill` span with the tokens the choice saved, and a `dropped` span if the
    model named a skill it was not offered. The one place the choice is made."""
    output = gateway.ask_json(
        Request("skill", CHOOSING_SYSTEM, catalog_prompt(question, skills), choice_schema(skills))
    )
    name = output["skill"]
    chosen = next((s for s in skills if s["name"] == name), None)
    catalog_tokens = estimate_tokens(catalog(skills))
    everything = sum(estimate_tokens(str(s["text"])) for s in skills)
    spans = []
    if chosen is None:
        if name != NO_SKILL:
            spans.append(Span("dropped", f"{name} is not a skill it was offered"))
        detail = f"{NO_SKILL} (catalog ~{catalog_tokens} tokens, all skills ~{everything}, saved ~{everything - catalog_tokens})"
    else:
        loaded = estimate_tokens(str(chosen["text"]))
        detail = (
            f"{chosen['name']} (catalog ~{catalog_tokens} tokens, skill ~{loaded}, "
            f"all skills ~{everything}, saved ~{everything - catalog_tokens - loaded})"
        )
    return chosen, [Span("skill", detail), *spans]


def skill_prompt(skill: Item | None) -> str:
    """The chosen skill's text as part of the system prompt; nothing if none was chosen."""
    if skill is None:
        return ""
    return f"Skill: {skill['name']}. Follow it for this answer.\n\n{skill['text']}"


def ask(
    question: str,
    gateway: ModelGateway,
    backend: KnowledgeBackend,
    session: str | None = None,
) -> Answer:
    """Answer as in Stage 3, under the skill the model chose for the question."""
    calls_before = len(gateway.calls)
    skills = read_skills()
    card = context_card(session, backend)
    search_text = f"{card[-1]['question']} {question}" if card else question
    # The choice reads the question as the search does, so a follow-up can still pick a skill.
    skill, skill_spans = choose_skill(search_text, skills, gateway) if skills else (None, [])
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
        concepts_prompt(book_concepts, {s["id"] for s in sections}),
        book_cards_prompt(book_cards),
        chapter_prompt(question, sections),
    ]
    prompt = "\n\n".join(part for part in parts if part)
    notes = backend.notes()
    system = "\n\n".join(
        part for part in (SYSTEM, notes_prompt(notes), skill_prompt(skill)) if part
    )
    output = gateway.ask_json(Request("ask", system, prompt, schema))
    cited, dropped = keep_shown(output["cited_sections"], {s["id"] for s in sections})
    notes_span = [Span("notes", ", ".join(str(n["id"]) for n in notes))] if notes else []
    trace = [
        *skill_spans,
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
    """Stage 4 as the evaluation runs it: no session, and what it can recall
    is whatever `load` put in the knowledge base."""
    backend = open_memory()
    return lambda question: ask(question, gateway, backend)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description="Ask a question, answered from the book (Stage 4).")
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
    except (GatewayError, SkillError) as error:
        print(gateway.summary())
        raise SystemExit(f"ask: {error}")
    print_answer(answer)
    print(gateway.summary())
