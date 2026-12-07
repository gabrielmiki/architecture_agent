"""The chapter's review page: one Markdown file to check a whole chapter.

It is written at the end of every `ingest` run, from the step files, so it
always shows the latest outputs. Later steps add their items to it.
"""

from pathlib import Path

from architecture_agent import step_files
from architecture_agent.model import (
    Checklist,
    DiscussionQuestion,
    Figure,
    Passage,
    Section,
    StyleCard,
)
from architecture_agent.passages import WORD_LIMIT, word_count
from architecture_agent.sections import heading_lookalikes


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


def checklist_block(checklists: list[Checklist]) -> list[str]:
    """The checklist's id and home section, then one bullet per entry."""
    if not checklists:
        return ["No checklist found.", ""]
    lines = []
    for checklist in checklists:
        lines += [f"{checklist['id']} (in {book_number(checklist['section_id'])})", ""]
        lines += [f"- {entry}" for entry in checklist["entries"]]
        lines.append("")
    return lines


def question_line(question: DiscussionQuestion) -> str:
    where = book_number(question["section_id"])
    return f"- {question['id']} (in {where}): {question['text']}"


def passage_lines(sections: list[Section], passages: list[Passage]) -> list[str]:
    """One line per section with passages: their count and size range."""
    lines = []
    for section in sections:
        sizes = [
            word_count(p["text"]) for p in passages if p["section_id"] == section["id"]
        ]
        if not sizes:
            continue
        if len(sizes) == 1:
            lines.append(f"- {section['number']}: 1 passage, {sizes[0]} words")
        else:
            size_range = f"{min(sizes)}-{max(sizes)}"
            lines.append(f"- {section['number']}: {len(sizes)} passages, {size_range} words")
    return lines


def card_block(card: StyleCard) -> list[str]:
    """One card: heading, then each field's text, quote and source section.
    A field whose quote failed its check gets a warning line."""
    lines = [f"### {card['id']} {card['name']} ({card['viewtype_id']})", ""]
    for name, field in card["fields"].items():
        where = book_number(field["section_id"])
        label = name.replace("_", " ").capitalize()  # "relation_to_other_styles"
        lines += [f"**{label}**: {field['text']}", "", f"> {field['quote']} ({where})", ""]
        if field["check"] == "failed":
            lines += [f"**⚠ Quote not found in {where}.**", ""]
    return lines


def failed_checks(cards: list[StyleCard]) -> int:
    return sum(
        field["check"] == "failed" for card in cards for field in card["fields"].values()
    )


def render(
    chapter: str,
    sections: list[Section],
    figures: list[Figure],
    checklists: list[Checklist],
    questions: list[DiscussionQuestion],
    passages: list[Passage],
    cards: list[StyleCard],
) -> str:
    total_words = sum(word_count(section["text"]) for section in sections)
    unmatched = [figure for figure in figures if not figure["image"]]
    too_long = [p for p in passages if word_count(p["text"]) > WORD_LIMIT]
    lines = [
        f"# Review: {chapter}",
        "",
        "## Counts",
        "",
        f"- Sections: {len(sections)}",
        f"- Words: {total_words}",
        f"- Figures: {len(figures)} ({len(unmatched)} unmatched)",
        f"- Checklist entries: {sum(len(c['entries']) for c in checklists)}",
        f"- Discussion questions: {len(questions)}",
        f"- Passages: {len(passages)} ({len(too_long)} over {WORD_LIMIT} words)",
        f"- Style cards: {len(cards)} ({failed_checks(cards)} failed quote check)",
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
        "## Checklist",
        "",
        *checklist_block(checklists),
        "## Discussion questions",
        "",
        *(question_line(question) for question in questions),
        "",
        "## Passages",
        "",
        "Per section: how many, and their sizes in words, heading path included.",
        "",
        *passage_lines(sections, passages),
        "",
        f"## Passages over {WORD_LIMIT} words",
        "",
        "Each is one sentence too long to cut. The embedder may miss its end.",
        "",
        *(f"- {p['id']} ({word_count(p['text'])} words)" for p in too_long),
        "",
        "## Style cards",
        "",
        "Check each card against its sections. A quote marked ⚠ was not found",
        "in the section it cites: the model may have invented or changed it.",
        "",
        *(line for card in cards for line in card_block(card)),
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
    page = render(
        chapter,
        sections,
        outputs[step_files.FIGURES],
        outputs[step_files.CHECKLIST],
        outputs[step_files.QUESTIONS],
        outputs[step_files.PASSAGES],
        outputs[step_files.CHECKED_CARDS],
    )
    path.write_text(page)
    return path
