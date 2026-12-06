"""The source catalogue: short chapter ids mapped to their PDF.

The PDFs are named like "2. A Tour of Some Module Styles _ ....pdf", so each id
maps to the file-name prefix that picks out its chapter.
"""

from pathlib import Path

from architecture_agent import config

CHAPTER_PREFIXES = {
    "prologue": "P. ",
    "part1": "Part I. ",
    "ch01": "1. ",
    "ch02": "2. ",
}


class ChapterError(Exception):
    """A chapter id that is unknown, or whose PDF cannot be found."""


def require_known_chapter(chapter: str) -> None:
    """Raise ChapterError unless the chapter id is in the catalogue."""
    if chapter not in CHAPTER_PREFIXES:
        known = ", ".join(CHAPTER_PREFIXES)
        raise ChapterError(f"Unknown chapter {chapter!r}. Known chapters: {known}")


def chapter_number(chapter: str) -> str:
    """The number the book gives the chapter: "2" for ch02, "P" for the prologue."""
    require_known_chapter(chapter)
    return CHAPTER_PREFIXES[chapter].removesuffix(". ")


def chapter_pdf(chapter: str) -> Path:
    """Return the PDF for a chapter id, or raise a clear error."""
    require_known_chapter(chapter)
    sources = config.sources_path()
    prefix = CHAPTER_PREFIXES[chapter]
    matches = sorted(sources.glob(f"{prefix}*.pdf"))
    if len(matches) != 1:
        raise ChapterError(
            f"Expected one PDF starting with {prefix!r} in {sources}, found {len(matches)}"
        )
    return matches[0]
