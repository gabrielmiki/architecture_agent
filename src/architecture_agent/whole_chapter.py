"""A whole chapter, ready to put in a prompt (Stage 1, with the chapter).

The sections are the mechanical output of step 3: they have no verdict of
their own. The chapter's review still gates their use: a chapter with an
item pending or changed has not been checked, so it is refused.
"""

import json
from pathlib import Path

from architecture_agent import config, step_files
from architecture_agent.catalogue import require_known_chapter
from architecture_agent.ingest import STEPS, read_outputs
from architecture_agent.model import Section
from architecture_agent.review_store import (
    item_states,
    load_review,
    reviewed_items,
)


class ChapterNotReady(Exception):
    """A chapter that cannot be used: not ingested, or its review is not done."""


def chapter_folder(chapter: str) -> Path:
    return config.data_path() / "ingest" / chapter


def items_to_recheck(chapter: str) -> list[str]:
    """Ids of the chapter's items the owner still has to check: pending, or
    changed since the verdict. Rejected items are a verdict too."""
    folder = chapter_folder(chapter)
    if not (folder / step_files.SECTIONS).exists():
        raise ChapterNotReady(f"{chapter} is not ingested: run `ingest {chapter}` first")
    items = reviewed_items(read_outputs(folder, STEPS))
    review = load_review(config.review_path(), chapter)
    states = item_states(items, review)
    return [item_id for item_id, state in states.items() if state in ("pending", "changed")]


def load_chapter_sections(chapter: str) -> list[Section]:
    """Every section of the chapter, in book order, if its review is done."""
    require_known_chapter(chapter)
    open_items = items_to_recheck(chapter)
    if open_items:
        shown = ", ".join(open_items[:5])
        more = f" and {len(open_items) - 5} more" if len(open_items) > 5 else ""
        raise ChapterNotReady(
            f"{chapter} still has {len(open_items)} items pending or changed "
            f"({shown}{more}): finish the review first"
        )
    return json.loads((chapter_folder(chapter) / step_files.SECTIONS).read_text())


def chapter_prompt(question: str, sections: list[Section]) -> str:
    """The chapter's sections, each labelled with its id so the model can cite
    it, then the question."""
    blocks = [f"[{s['id']}] {s['number']} {s['title']}\n{s['text']}" for s in sections]
    return "\n\n".join([*blocks, f"Question: {question}"])
