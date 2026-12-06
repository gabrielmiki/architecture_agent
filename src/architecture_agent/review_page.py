"""The chapter's review page: one Markdown file to check a whole chapter.

It is written at the end of every `ingest` run, from the step files, so it
always shows the latest outputs. Later steps add their items to it.
"""

from pathlib import Path

from architecture_agent.model import Section
from architecture_agent.sections import heading_lookalikes


def word_count(text: str) -> int:
    return len(text.split())


def tree_line(section: Section) -> str:
    """One indented list item: "  - 2.1 Hedge Style (0 words)"."""
    depth = section["number"].count(".")  # the chapter itself is depth 0
    words = word_count(section["text"])
    return f"{'  ' * depth}- {section['number']} {section['title']} ({words} words)"


def render(chapter: str, sections: list[Section]) -> str:
    total_words = sum(word_count(section["text"]) for section in sections)
    lines = [
        f"# Review: {chapter}",
        "",
        "## Counts",
        "",
        f"- Sections: {len(sections)}",
        f"- Words: {total_words}",
        "",
        "## Section tree",
        "",
        *(tree_line(section) for section in sections),
        "",
        "## Lines kept as text that look like headings",
        "",
        "Check that none of these is a real heading the numbering rule rejected.",
        "",
        *(
            f"- in {section['number']}: `{line}`"
            for section in sections
            for line in heading_lookalikes(section)
        ),
    ]
    return "\n".join(lines) + "\n"


def write_review_page(chapter: str, sections: list[Section], review_folder: Path) -> Path:
    review_folder.mkdir(parents=True, exist_ok=True)
    path = review_folder / f"{chapter}.md"
    path.write_text(render(chapter, sections))
    return path
