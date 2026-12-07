"""Step 7: one style card per style, filled by the model from the style's sections.

The book describes every style with the same six subsections (overview;
elements, relations, and properties; what it is for; notations; relation to
other styles; examples). Code finds them by position and title pattern,
because the titles vary: 2.6 is "Data Model", not "Data Model Style", and
its fifth subsection says "Relations". The model only writes the card.
"""

import re

from architecture_agent.catalogue import chapter_viewtype
from architecture_agent.gateway import ModelGateway, Request
from architecture_agent.model import Section, StyleCard

# The style template's subsection titles, in the book's order. A section is
# a style when its children match these, one by one.
TEMPLATE = [
    re.compile(r"Overview"),
    re.compile(r"Elements, Relations,? and Properties"),
    re.compile(r"What .+ Is For"),
    re.compile(r"Notations?\b.*"),
    re.compile(r"Relations? to Other Styles"),
    re.compile(r"Examples?\b.*"),
]

# The card's fields, in order, each with what the model is asked to write.
CARD_FIELDS = {
    "elements": "the kinds of elements the style has",
    "relations": "the kinds of relations between its elements",
    "properties": "the properties its elements and relations carry",
    "purpose": "what the style is for",
    "notations": "how views in the style are drawn or written",
    "relation_to_other_styles": "how the style relates to other styles",
}


def card_schema(fields: dict[str, str], section_ids: list[str] | None = None) -> dict:
    """The JSON schema of a card with these fields. With `section_ids`, a
    field may only cite one of those sections. Viewtype cards use it too."""
    section_id: dict = {"type": "string"}
    if section_ids:
        section_id["enum"] = section_ids
    field = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "quote": {"type": "string"},
            "section_id": section_id,
        },
        "required": ["text", "quote", "section_id"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {name: field for name in fields},
        "required": list(fields),
        "additionalProperties": False,
    }


CARD_SCHEMA = card_schema(CARD_FIELDS)

# How to fill a field: the same for style and viewtype cards.
FIELD_RULES = """\
For each field:
- text: one to three sentences in your own words. Do not copy the book.
- quote: a short passage, at most 25 words, copied exactly from one section, \
that supports the text. Copy it character for character; never fix or \
shorten words inside it.
- section_id: the id of the section the quote comes from.

If the sections say nothing for a field, say so in the text and quote the \
sentence that comes closest."""

SYSTEM = """\
You summarise one architecture style from a book on documenting software \
architectures, for a study card.

You get the style's sections, each headed by its id in square brackets. \
Fill every field of the card:

{fields}

""" + FIELD_RULES


def template_children(section: Section, sections: list[Section]) -> list[Section] | None:
    """The section's six template subsections, or None if it is not a style."""
    children = [s for s in sections if s["parent_id"] == section["id"]]
    if len(children) != len(TEMPLATE):
        return None
    for child, pattern in zip(children, TEMPLATE):
        if not pattern.fullmatch(child["title"]):
            return None
    return children


def style_prompt(style: Section, children: list[Section]) -> str:
    parts = [f"Style: {style['title']}"]
    for child in children:
        parts.append(f"[{child['id']}] {child['title']}\n{child['text']}")
    return "\n\n".join(parts)


def find_styles(sections: list[Section]) -> list[tuple[Section, list[Section]]]:
    """Every style in the chapter, in book order, with its template subsections."""
    styles = []
    for section in sections:
        children = template_children(section, sections)
        if children is not None:
            styles.append((section, children))
    return styles


def build_style_cards(
    chapter: str, sections: list[Section], gateway: ModelGateway
) -> list[StyleCard]:
    """One card per style in the chapter, in book order: one model call each."""
    styles = find_styles(sections)
    if not styles:
        return []
    viewtype_id = chapter_viewtype(chapter)
    system = SYSTEM.format(
        fields="\n".join(f"- {name}: {what}" for name, what in CARD_FIELDS.items())
    )
    cards = []
    for style, children in styles:
        card_id = f"style:{style['number']}"
        output = gateway.ask_json(
            Request(
                task=card_id,
                system=system,
                prompt=style_prompt(style, children),
                schema=card_schema(CARD_FIELDS, [child["id"] for child in children]),
            )
        )
        cards.append(
            StyleCard(
                id=card_id,
                name=style["title"],
                viewtype_id=viewtype_id,
                section_id=style["id"],
                fields={name: output[name] for name in CARD_FIELDS},
            )
        )
    return cards
