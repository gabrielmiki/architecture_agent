"""The chapter's review page: one Markdown file to check a whole chapter.

It is written at the end of every `ingest` run and after every `review`
command, from the step files and the review file, so it always shows the
latest outputs and each item's review state.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from architecture_agent import step_files
from architecture_agent.concepts import name_key
from architecture_agent.model import (
    CardField,
    Checklist,
    Concept,
    DiscussionQuestion,
    Figure,
    Passage,
    ProposedConcept,
    Section,
    StyleCard,
    ViewtypeCard,
)
from architecture_agent.passages import WORD_LIMIT, word_count
from architecture_agent.review_store import Review, State
from architecture_agent.sections import heading_lookalikes

# Every concept the other chapters approved, with the chapter it is from.
Elsewhere = list[tuple[str, Concept]]


class Match(NamedTuple):
    """Another chapter's approved concept that may be the same as this one."""

    chapter: str
    concept: Concept
    synonym: str | None  # None: same id; else its synonym this concept is named by


def matches(concept: Mapping[str, Any], elsewhere: Elsewhere) -> list[Match]:
    """The other chapters' concepts with the same id, and those with a synonym
    that is one of this concept's names: "garden bed" here, when another
    chapter's "bed" lists "garden bed" as a synonym. The pipeline does not
    merge on another chapter's synonym, so the owner decides."""
    own_names = {name_key(name) for name in [concept["name"], *concept["synonyms"]]}
    found = []
    for chapter, other in elsewhere:
        if other["id"] == concept["id"]:
            found.append(Match(chapter, other, None))
            continue
        shared = [s for s in other["synonyms"] if name_key(s) in own_names]
        if shared:
            found.append(Match(chapter, other, shared[0]))
    return found


def match_note(match: Match) -> str:
    """The line under a concept that shows another chapter's definition."""
    definition = match.concept["definition"]["text"]
    if match.synonym is None:
        return f"Also defined in {match.chapter}: {definition}"
    return (
        f"Might be {match.concept['id']} in {match.chapter},"
        f" which has the synonym “{match.synonym}”: {definition}"
    )


def match_reasons(found: list[Match]) -> list[str]:
    """Why a pending concept is in Needs a look, from its matches."""
    same_id = [m.chapter for m in found if m.synonym is None]
    reasons = [f"also defined in {', '.join(same_id)}"] if same_id else []
    reasons += [
        f"might be {m.concept['id']} in {m.chapter}" for m in found if m.synonym is not None
    ]
    return reasons


def tree_line(section: Section) -> str:
    """One indented list item: "  - 2.1 Hedge Style (0 words)"."""
    depth = section["number"].count(".")  # the chapter itself is depth 0
    words = word_count(section["text"])
    return f"{'  ' * depth}- {section['number']} {section['title']} ({words} words)"


def book_number(item_id: str | None) -> str:
    """The book's own numbering: "section:2.1.4" -> "2.1.4"; "?" for no id."""
    return item_id.split(":", 1)[1] if item_id else "?"


def figure_block(chapter: str, figure: Figure, state: State) -> list[str]:
    """One figure: heading, picture, caption, mentions."""
    if figure["image"]:
        # The page lives in data/review/, the images in data/ingest/<chapter>/.
        picture = f"![{figure['id']}](../ingest/{chapter}/{figure['image']})"
    else:
        picture = "No picture found."
    mentions = ", ".join(book_number(id) for id in figure["mentioned_in"]) or "nowhere"
    return [
        f"### {figure['id']} (in {book_number(figure['section_id'])}) · {state}",
        "",
        picture,
        "",
        figure["caption"],
        "",
        f"Mentioned in: {mentions}",
        "",
    ]


def checklist_block(checklists: list[Checklist], states: dict[str, State]) -> list[str]:
    """The checklist's id and home section, then one bullet per entry."""
    if not checklists:
        return ["No checklist found.", ""]
    lines = []
    for checklist in checklists:
        where = book_number(checklist["section_id"])
        lines += [f"{checklist['id']} (in {where}) · {states[checklist['id']]}", ""]
        lines += [f"- {entry}" for entry in checklist["entries"]]
        lines.append("")
    return lines


def question_line(question: DiscussionQuestion, state: State) -> str:
    where = book_number(question["section_id"])
    return f"- {question['id']} (in {where}) · {state}: {question['text']}"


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


def field_lines(label: str, field: CardField) -> list[str]:
    """A field's text, its quote and source section, and a warning line if
    the quote failed its check."""
    where = book_number(field["section_id"])
    lines = [f"**{label}**: {field['text']}", "", f"> {field['quote']} ({where})", ""]
    if field["check"] == "failed":
        lines += [f"**⚠ Quote not found in {where}.**", ""]
    return lines


def card_block(heading: str, fields: dict[str, CardField]) -> list[str]:
    """One card: its heading, then each field."""
    lines = [f"### {heading}", ""]
    for name, field in fields.items():
        label = name.replace("_", " ").capitalize()  # "relation_to_other_styles"
        lines += field_lines(label, field)
    return lines


def concept_block(concept: Concept, state: State, elsewhere: Elsewhere) -> list[str]:
    """One concept: synonyms, definition with its quote, the sections about it,
    and the definition of each other chapter's concept that may be the same."""
    synonyms = ", ".join(concept["synonyms"]) or "none"
    sections = ", ".join(book_number(id) for id in concept["sections"])
    also = [match_note(match) for match in matches(concept, elsewhere)]
    return [
        f"### {concept['id']} · {state}",
        "",
        f"Synonyms: {synonyms}",
        "",
        *field_lines("Definition", concept["definition"]),
        f"Sections: {sections}",
        "",
        *(line for note in also for line in (note, "")),
    ]


def dropped_line(proposed: ProposedConcept) -> str:
    where = book_number(proposed["definition"]["section_id"])
    return f'- {proposed["name"]}: "{proposed["definition"]["quote"]}" ({where})'


def failed_checks(cards: list[StyleCard] | list[ViewtypeCard]) -> int:
    return sum(
        field["check"] == "failed" for card in cards for field in card["fields"].values()
    )


def doubts(item: Mapping[str, Any]) -> list[str]:
    """What the extraction itself warns about in an item, whatever its verdict."""
    fields = list(item.get("fields", {}).values())  # a card's fields
    if "definition" in item:  # a concept's definition is a field too
        fields.append(item["definition"])
    reasons = []
    if any(field["check"] == "failed" for field in fields):
        reasons.append("failed quote check")
    if "image" in item and not item["image"]:
        reasons.append("no picture")
    if "caption" in item and not item["section_id"]:
        reasons.append("caption not found in the section text")
    return reasons


def needs_a_look(
    items: Sequence[Mapping[str, Any]], states: dict[str, State], elsewhere: Elsewhere
) -> list[str]:
    """The items to check first: those changed since the owner's verdict, then
    pending items the extraction warns about, or concepts another chapter may
    also define. Items already judged as they are now are left out."""

    def reasons(item: Mapping[str, Any]) -> list[str]:
        if "synonyms" not in item:  # not a concept
            return doubts(item)
        return doubts(item) + match_reasons(matches(item, elsewhere))

    changed = [
        f"- {item['id']} · changed: changed since the verdict"
        for item in items
        if states[item["id"]] == "changed"
    ]
    warned = [
        f"- {item['id']} · pending: {', '.join(reasons(item))}"
        for item in items
        if states[item["id"]] == "pending" and reasons(item)
    ]
    to_check = changed + warned
    if not to_check:
        to_check = ["Nothing."]
    return ["## Needs a look", "", *to_check, ""]


def corrections_block(review: Review) -> list[str]:
    """Every correction in the review file: the item, the field, my wording."""
    lines = [
        f"- {item_id}, {path}: {text}"
        for item_id, entry in review.items()
        for path, text in entry.get("corrections", {}).items()
    ]
    return ["## Corrections", "", *(lines or ["None."]), ""]


def summary_block(states: dict[str, State]) -> list[str]:
    """How far the chapter's review has got. Corrected items count as approved."""
    count = Counter(states.values())
    return [
        "## Review summary",
        "",
        f"- Approved: {count['approved'] + count['corrected']}"
        f" ({count['corrected']} corrected)",
        f"- Pending: {count['pending']}",
        f"- Changed since the verdict: {count['changed']}",
        f"- Rejected: {count['rejected']}",
        "",
    ]


def render(
    chapter: str,
    sections: list[Section],
    figures: list[Figure],
    checklists: list[Checklist],
    questions: list[DiscussionQuestion],
    passages: list[Passage],
    cards: list[StyleCard],
    viewtype_cards: list[ViewtypeCard],
    concepts: list[Concept],
    dropped_concepts: list[ProposedConcept],
    states: dict[str, State],
    review: Review,
    elsewhere: Elsewhere,
) -> str:
    total_words = sum(word_count(section["text"]) for section in sections)
    unmatched = [figure for figure in figures if not figure["image"]]
    too_long = [p for p in passages if word_count(p["text"]) > WORD_LIMIT]
    failed_concepts = sum(c["definition"]["check"] == "failed" for c in concepts)
    items = [*viewtype_cards, *cards, *concepts, *figures, *checklists, *questions]
    lines = [
        f"# Review: {chapter}",
        "",
        *needs_a_look(items, states, elsewhere),
        "## Counts",
        "",
        f"- Sections: {len(sections)}",
        f"- Words: {total_words}",
        f"- Figures: {len(figures)} ({len(unmatched)} unmatched)",
        f"- Checklist entries: {sum(len(c['entries']) for c in checklists)}",
        f"- Discussion questions: {len(questions)}",
        f"- Passages: {len(passages)} ({len(too_long)} over {WORD_LIMIT} words)",
        f"- Viewtype cards: {len(viewtype_cards)}"
        f" ({failed_checks(viewtype_cards)} failed quote check)",
        f"- Style cards: {len(cards)} ({failed_checks(cards)} failed quote check)",
        f"- Concepts: {len(concepts)} ({failed_concepts} failed quote check,"
        f" {len(dropped_concepts)} dropped)",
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
        *checklist_block(checklists, states),
        "## Discussion questions",
        "",
        *(question_line(question, states[question["id"]]) for question in questions),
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
        "## Viewtype cards",
        "",
        "Check each card against its sections. A quote marked ⚠ was not found",
        "in the section it cites: the model may have invented or changed it.",
        "",
        *(
            line
            for card in viewtype_cards
            for line in card_block(
                f"{card['id']} {card['name']} · {states[card['id']]}", card["fields"]
            )
        ),
        "## Style cards",
        "",
        "Check each card against its sections. A quote marked ⚠ was not found",
        "in the section it cites: the model may have invented or changed it.",
        "",
        *(
            line
            for card in cards
            for line in card_block(
                f"{card['id']} {card['name']} ({card['viewtype_id']})"
                f" · {states[card['id']]}",
                card["fields"],
            )
        ),
        "## Concepts",
        "",
        "Only terms the chapter defines. Concepts that share a name were merged,",
        "within the chapter and with the concepts of chapters already ingested.",
        "",
        "A concept another chapter approved, under the same id or as a synonym,",
        "shows that chapter's definition.",
        "Same meaning: approve it, and the knowledge base keeps both definitions.",
        "Different meaning: give it a name of its own, which gives it its own id:",
        f'`uv run review {chapter} correct <id> name "<new name>"`.',
        "",
        *(
            line
            for concept in concepts
            for line in concept_block(
                concept, states[concept["id"]], elsewhere
            )
        ),
        "## Concepts dropped",
        "",
        "Proposed by the model, but the quote does not name the term, so it",
        "cannot be its definition.",
        "",
        *(dropped_line(proposed) for proposed in dropped_concepts),
        "",
        "## Figures",
        "",
        *(
            line
            for figure in figures
            for line in figure_block(chapter, figure, states[figure["id"]])
        ),
        *corrections_block(review),
        *summary_block(states),
    ]
    return "\n".join(lines) + "\n"


def write_review_page(
    chapter: str,
    outputs: dict,
    states: dict[str, State],
    review: Review,
    elsewhere: Elsewhere,
    review_folder: Path,
) -> Path:
    """Render the page from the step outputs, keyed by file name, the review
    state of each item, the owner's review file, and the concepts other
    chapters approved."""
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
        outputs[step_files.CHECKED_VIEWTYPE_CARDS],
        outputs[step_files.CHECKED_CONCEPTS],
        outputs[step_files.DROPPED_CONCEPTS],
        states,
        review,
        elsewhere,
    )
    path.write_text(page)
    return path
