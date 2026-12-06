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
