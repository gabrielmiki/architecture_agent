"""Step 6: split each section into passages small enough to embed whole.

The embedding model reads only about 128 tokens (ADR 0002), so a passage
holds at most about 90 words, heading path included. Passages are cut only
between sentences and never cross a section boundary: each one points to
its section, which a match brings in whole (small-to-big).
"""

import re

from architecture_agent.chapter_end import BULLET, CHECKLIST_TITLE, QUESTIONS_TITLE
from architecture_agent.model import Passage, Section

WORD_LIMIT = 90

# Step 5 made items of these sections. As passages they would compete with
# the body text, and a discussion question would retrieve its own text.
ITEM_SECTION_TITLES = {CHECKLIST_TITLE, QUESTIONS_TITLE}

# The space after a sentence's end (".", "?" or "!", maybe followed by a
# closing quote or bracket) when the next sentence starts with a capital.
SENTENCE_BREAK = re.compile(r"(?:(?<=[.?!])|(?<=[.?!][\"”’)]))\s+(?=[A-Z\"“(])")


def word_count(text: str) -> int:
    return len(text.split())


def heading_path(section: Section, by_id: dict[str, Section]) -> str:
    """The titles from the chapter down to the section:
    "A Made-Up Chapter > Hedge Style > Overview"."""
    titles = []
    current: Section | None = section
    while current is not None:
        titles.append(current["title"])
        parent_id = current["parent_id"]
        current = by_id[parent_id] if parent_id else None
    return " > ".join(reversed(titles))


def sentences(text: str) -> list[str]:
    """The sentences of a section's text, wrapped lines joined.

    A bullet line always starts a new sentence: list items often have no
    full stop to end the one before.
    """
    blocks: list[list[str]] = [[]]  # runs of lines, split before each bullet
    for line in text.splitlines():
        if line.startswith(BULLET) and blocks[-1]:
            blocks.append([])
        blocks[-1].append(line.strip())
    found = []
    for block in blocks:
        joined = " ".join(" ".join(block).split())
        found += [sentence for sentence in SENTENCE_BREAK.split(joined) if sentence]
    return found


def section_passages(section: Section, heading: str) -> list[Passage]:
    """Fill each passage with whole sentences while they fit in WORD_LIMIT."""
    groups: list[list[str]] = []  # the sentences of each passage
    words = 0  # in the last group, heading included
    for sentence in sentences(section["text"]):
        size = word_count(sentence)
        if not groups or words + size > WORD_LIMIT:
            groups.append([])
            words = word_count(heading)
        groups[-1].append(sentence)
        words += size
    return [
        Passage(
            id=f"passage:{section['number']}:{number}",
            section_id=section["id"],
            text=f"{heading}\n{' '.join(group)}",
        )
        for number, group in enumerate(groups, start=1)
    ]


def build_passages(sections: list[Section]) -> list[Passage]:
    """The passages of every body section, in book order."""
    by_id = {section["id"]: section for section in sections}
    return [
        passage
        for section in sections
        if section["title"] not in ITEM_SECTION_TITLES
        for passage in section_passages(section, heading_path(section, by_id))
    ]
