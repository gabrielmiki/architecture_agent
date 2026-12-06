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


def chapter_pdf(chapter: str) -> Path:
    """Return the PDF for a chapter id, or raise a clear error."""
    if chapter not in CHAPTER_PREFIXES:
        known = ", ".join(CHAPTER_PREFIXES)
        raise ValueError(f"Unknown chapter {chapter!r}. Known chapters: {known}")

    sources = config.sources_path()
    prefix = CHAPTER_PREFIXES[chapter]
    matches = sorted(sources.glob(f"{prefix}*.pdf"))
    if len(matches) != 1:
        raise FileNotFoundError(
            f"Expected one PDF starting with {prefix!r} in {sources}, found {len(matches)}"
        )
    return matches[0]
