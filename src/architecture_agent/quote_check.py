"""Step 8: check that every quote on a card is really in the section it cites.

No model is involved: code compares the quote with the section's text. A
field whose quote is not found is marked "failed" and kept, so the review
page can show what the model wrote next to the failed check.
"""

import re
from typing import TypeVar

from architecture_agent.model import CardField, Concept, Section, StyleCard, ViewtypeCard

# Style cards and viewtype cards: both hold their fields the same way.
Card = TypeVar("Card", StyleCard, ViewtypeCard)

# A hyphen between two letters, maybe followed by a line break: "self-
# explaining", "well-known". The cleaner (step 2) joins words split at a
# line end, and sometimes joins a real hyphenated word too ("selfexplaining").
# Dropping every such hyphen on both sides lets "self-explaining" match.
HYPHEN = re.compile(r"(?<=\w)-\s*(?=\w)")

# An em or en dash with whitespace around it. The book sets dashes without
# spaces ("module—the parent"), but a line can break next to one, and the
# break would read as a space: "module —the parent". Dropping the whitespace
# on both sides makes the two spellings the same.
DASH = re.compile(r"\s*([—–])\s*")


def normalise(text: str) -> str:
    """Hyphens between letters dropped, whitespace around dashes dropped,
    every other run of whitespace one space."""
    return " ".join(DASH.sub(r"\1", HYPHEN.sub("", text)).split())


def quote_found(field: CardField, texts: dict[str, str]) -> bool:
    """True if the quote is in the text of the section the field cites."""
    section_text = texts.get(field["section_id"])
    if section_text is None or not field["quote"].strip():
        return False
    return normalise(field["quote"]) in normalise(section_text)


def check_cards(cards: list[Card], sections: list[Section]) -> list[Card]:
    """The cards again, with each field's check marked "passed" or "failed"."""
    texts = {section["id"]: section["text"] for section in sections}
    return [
        {
            **card,
            "fields": {
                name: {
                    **field,
                    "check": "passed" if quote_found(field, texts) else "failed",
                }
                for name, field in card["fields"].items()
            },
        }
        for card in cards
    ]


def check_concepts(concepts: list[Concept], sections: list[Section]) -> list[Concept]:
    """The concepts again, with each definition's check marked like a card field's."""
    texts = {section["id"]: section["text"] for section in sections}
    return [
        {
            **concept,
            "definition": {
                **concept["definition"],
                "check": "passed" if quote_found(concept["definition"], texts) else "failed",
            },
        }
        for concept in concepts
    ]
