"""Step 7: the viewtype card, filled by the model from the viewtype's sections.

A viewtype is described with its own template: overview; elements,
relations, and properties; what it is for; notations; relation to other
views. In the book a whole chapter does this (Ch 1, "Module Views"), so the
template sections are the chapter's first five subsections, followed by the
checklist and the questions. Code finds them by position and title pattern;
the model only writes the card, as it does for styles.
"""

import re

from architecture_agent.catalogue import ChapterError, chapter_viewtype
from architecture_agent.gateway import ModelGateway, Request
from architecture_agent.model import Section, ViewtypeCard
from architecture_agent.style_cards import FIELD_RULES, card_schema

# The viewtype template's subsection titles, in the book's order. A section
# is a viewtype when its first five children match these, one by one.
TEMPLATE = [
    re.compile(r"Overview"),
    re.compile(r"Elements, Relations,? and Properties\b.*"),  # "... of Module Views"
    re.compile(r"What .+ (Is|Are) For"),
    re.compile(r"Notations?\b.*"),
    re.compile(r"Relations? to Other Views"),
]

# The card's fields, in order. The same as a style card's, except the last.
VIEWTYPE_FIELDS = {
    "elements": "the kinds of elements the viewtype has",
    "relations": "the kinds of relations between its elements",
    "properties": "the properties its elements and relations carry",
    "purpose": "what views of this viewtype are for",
    "notations": "how views of this viewtype are drawn or written",
    "relation_to_other_views": "how the viewtype relates to other views",
}

VIEWTYPE_CARD_SCHEMA = card_schema(VIEWTYPE_FIELDS)

SYSTEM = """\
You summarise one viewtype from a book on documenting software \
architectures, for a study card. A viewtype is a family of views; its \
styles are described elsewhere.

You get the viewtype's sections, each headed by its id in square brackets. \
Fill every field of the card:

{fields}

""" + FIELD_RULES


def template_children(section: Section, sections: list[Section]) -> list[Section] | None:
    """The section's five template subsections, or None if it is not a viewtype."""
    children = [s for s in sections if s["parent_id"] == section["id"]]
    if len(children) < len(TEMPLATE):
        return None
    for child, pattern in zip(children, TEMPLATE):
        if not pattern.fullmatch(child["title"]):
            return None
    return children[: len(TEMPLATE)]


def with_subsections(children: list[Section], sections: list[Section]) -> list[Section]:
    """The template sections and everything below them, in book order.
    Ch 1 splits "Elements, Relations, and Properties" into 1.2.1-1.2.3."""
    numbers = [child["number"] for child in children]
    return [
        s
        for s in sections
        if any(s["number"] == n or s["number"].startswith(n + ".") for n in numbers)
    ]


def viewtype_prompt(viewtype: Section, parts: list[Section]) -> str:
    lines = [f"Viewtype: {viewtype['title']}"]
    for part in parts:
        lines.append(f"[{part['id']}] {part['title']}\n{part['text']}")
    return "\n\n".join(lines)


def build_viewtype_cards(
    chapter: str, sections: list[Section], gateway: ModelGateway
) -> list[ViewtypeCard]:
    """The chapter's viewtype card, if it has a viewtype section: one model call.

    A list, like the other step outputs; it holds at most one card, since the
    card's id comes from the chapter's viewtype in the catalogue.
    """
    found = []
    for section in sections:
        children = template_children(section, sections)
        if children is not None:
            found.append((section, children))
    if not found:
        return []
    if len(found) > 1:
        numbers = ", ".join(section["number"] for section, _ in found)
        raise ChapterError(f"{chapter} has more than one viewtype section: {numbers}")

    viewtype, children = found[0]
    card_id = chapter_viewtype(chapter)
    parts = with_subsections(children, sections)
    system = SYSTEM.format(
        fields="\n".join(f"- {name}: {what}" for name, what in VIEWTYPE_FIELDS.items())
    )
    output = gateway.ask_json(
        Request(
            task=card_id,
            system=system,
            prompt=viewtype_prompt(viewtype, parts),
            schema=card_schema(VIEWTYPE_FIELDS, [part["id"] for part in parts]),
        )
    )
    return [
        ViewtypeCard(
            id=card_id,
            name=viewtype["title"],
            section_id=viewtype["id"],
            fields={name: output[name] for name in VIEWTYPE_FIELDS},
        )
    ]
