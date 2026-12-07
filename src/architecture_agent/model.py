"""The shapes of the data the ingestion steps pass along and write to disk."""

import re
from typing import Literal, NotRequired, TypedDict


class Page(TypedDict):
    page: int  # 1-based page number in the PDF
    text: str


class Section(TypedDict):
    id: str  # "section:2.4.1"
    number: str  # "2.4.1"
    title: str
    parent_id: str | None  # None only for the chapter itself
    text: str


def section_id(number: str) -> str:
    """The stable id of a section, taken from the book's numbering."""
    return f"section:{number}"


class Figure(TypedDict):
    id: str  # "fig:2.4" or "table:2.1"
    number: str  # "2.4"
    caption: str
    image: str | None  # "images/fig_2.4.png", None when no picture was found
    section_id: str | None  # the section the caption sits in; None if not found
    mentioned_in: list[str]  # ids of the sections whose text names it


class Checklist(TypedDict):
    id: str  # "checklist:ch02": a chapter has at most one
    section_id: str  # the section it is the text of
    entries: list[str]  # one per bullet, its wrapped lines joined


class DiscussionQuestion(TypedDict):
    id: str  # "question:ch02:3"
    number: int  # as the chapter numbers it
    section_id: str
    text: str  # its wrapped lines joined


class Passage(TypedDict):
    id: str  # "passage:2.4.1:3": the third passage of section 2.4.1
    section_id: str  # the one section it was cut from
    text: str  # the section's heading path, a line break, then whole sentences


class CardField(TypedDict):
    text: str  # the card's own words
    quote: str  # copied from the book, to support the text
    section_id: str  # the section the quote comes from
    # Added by the quote check (step 8): "passed" or "failed". A field that
    # failed is kept, so the review page can show it.
    check: NotRequired[Literal["passed", "failed"]]


class StyleCard(TypedDict):
    id: str  # "style:2.4"
    name: str  # the style section's title: "Layered Style", "Data Model"
    viewtype_id: str  # "viewtype:module"
    section_id: str  # the style's own section
    fields: dict[str, CardField]  # keyed by CARD_FIELDS, in that order


class ViewtypeCard(TypedDict):
    id: str  # "viewtype:module"
    name: str  # the viewtype section's title: "Module Views"
    section_id: str  # the viewtype's own section
    fields: dict[str, CardField]  # keyed by VIEWTYPE_FIELDS, in that order


class ProposedConcept(TypedDict):
    """A concept as the model proposes it, before code gives it an id."""

    name: str  # the term, as the book writes it, in the singular: "view"
    synonyms: list[str]  # other names the book uses for the same term
    definition: CardField  # the definition in the card's own words, and its quote
    sections: list[str]  # ids of the sections that define or explain it


class Concept(ProposedConcept):
    id: str  # "concept:view": from the canonical name


def concept_id(name: str) -> str:
    """The stable id of a concept: "Architecture View" -> "concept:architecture-view"."""
    return "concept:" + "-".join(re.findall(r"\w+", name.lower()))
