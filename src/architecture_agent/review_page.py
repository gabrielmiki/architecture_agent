"""The chapter's review page: one Markdown file to check a whole chapter.

It is written at the end of every `ingest` run, from the step files, so it
always shows the latest outputs. Later steps add their items to it.
"""

from pathlib import Path

from architecture_agent import step_files
from architecture_agent.model import Figure, Section
from architecture_agent.sections import heading_lookalikes


def word_count(text: str) -> int:
    return len(text.split())


def tree_line(section: Section) -> str:
    """One indented list item: "  - 2.1 Hedge Style (0 words)"."""
    depth = section["number"].count(".")  # the chapter itself is depth 0
    words = word_count(section["text"])
    return f"{'  ' * depth}- {section['number']} {section['title']} ({words} words)"


def book_number(item_id: str | None) -> str:
    """The book's own numbering: "section:2.1.4" -> "2.1.4"; "?" for no id."""
    return item_id.split(":", 1)[1] if item_id else "?"


def figure_block(chapter: str, figure: Figure) -> list[str]:
    """One figure: heading, picture, caption, mentions."""
    if figure["image"]:
        # The page lives in data/review/, the images in data/ingest/<chapter>/.
        picture = f"![{figure['id']}](../ingest/{chapter}/{figure['image']})"
    else:
        picture = "No picture found."
    mentions = ", ".join(book_number(id) for id in figure["mentioned_in"]) or "nowhere"
    return [
        f"### {figure['id']} (in {book_number(figure['section_id'])})",
        "",
        picture,
        "",
        figure["caption"],
        "",
        f"Mentioned in: {mentions}",
        "",
    ]


def render(chapter: str, sections: list[Section], figures: list[Figure]) -> str:
    total_words = sum(word_count(section["text"]) for section in sections)
    unmatched = [figure for figure in figures if not figure["image"]]
    lines = [
        f"# Review: {chapter}",
        "",
        "## Counts",
        "",
        f"- Sections: {len(sections)}",
        f"- Words: {total_words}",
        f"- Figures: {len(figures)} ({len(unmatched)} unmatched)",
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
        "",
        "## Unmatched figures",
        "",
        "Captions with no picture before the next caption or heading.",
        "",
        *(
            f"- {figure['id']} in {book_number(figure['section_id'])}: {figure['caption']}"
            for figure in unmatched
        ),
        "",
        "## Captions not found in the section text",
        "",
        "Their text is still in some section. Check the step files edited by hand.",
        "",
        *(
            f"- {figure['id']}: {figure['caption']}"
            for figure in figures
            if not figure["section_id"]
        ),
        "",
        "## Figures",
        "",
        *(line for figure in figures for line in figure_block(chapter, figure)),
    ]
    return "\n".join(lines) + "\n"


def write_review_page(chapter: str, outputs: dict, review_folder: Path) -> Path:
    """Render the page from the step outputs, keyed by file name."""
    review_folder.mkdir(parents=True, exist_ok=True)
    path = review_folder / f"{chapter}.md"
    sections = outputs[step_files.SECTIONS_WITHOUT_CAPTIONS]
    path.write_text(render(chapter, sections, outputs[step_files.FIGURES]))
    return path
