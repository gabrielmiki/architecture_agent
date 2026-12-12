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

# The viewtype a chapter describes (Ch 1) or its styles belong to (Ch 2).
# Chapters with neither are not listed.
CHAPTER_VIEWTYPES = {
    "ch01": "module",
    "ch02": "module",
}


class ChapterError(Exception):
    """A chapter id that is unknown, or whose PDF cannot be found."""


def require_known_chapter(chapter: str) -> None:
    """Raise ChapterError unless the chapter id is in the catalogue."""
    if chapter not in CHAPTER_PREFIXES:
        known = ", ".join(CHAPTER_PREFIXES)
        raise ChapterError(f"Unknown chapter {chapter!r}. Known chapters: {known}")


def chapter_number(chapter: str) -> str:
    """The number the book gives the chapter: "2" for ch02, "P" for the
    prologue, "I" for Part I (its headings are numbered "I.1", "I.2", ...)."""
    return chapter_title_prefix(chapter).removesuffix(". ").split()[-1]


def chapter_of_section(section_id: str) -> str:
    """The chapter a section id belongs to: "ch02" for "section:2.4.1"."""
    number = section_id.removeprefix("section:").split(".")[0]
    for chapter in CHAPTER_PREFIXES:
        if chapter_number(chapter) == number:
            return chapter
    raise ChapterError(f"{section_id!r} is in no chapter of the catalogue")


def chapter_title_prefix(chapter: str) -> str:
    """What starts the chapter's title line, and its PDF's name: "2. ", "Part I. "."""
    require_known_chapter(chapter)
    return CHAPTER_PREFIXES[chapter]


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


def chapter_viewtype(chapter: str) -> str:
    """The id of the chapter's viewtype: "viewtype:module" for ch01 and ch02."""
    require_known_chapter(chapter)
    if chapter not in CHAPTER_VIEWTYPES:
        raise ChapterError(
            f"Chapter {chapter!r} has styles or a viewtype section,"
            " but no viewtype in the catalogue"
        )
    return f"viewtype:{CHAPTER_VIEWTYPES[chapter]}"
