"""The shapes of the data the ingestion steps pass along and write to disk."""

from typing import TypedDict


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
