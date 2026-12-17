"""The knowledge base and the contract its storage must keep (ADR 0001).

SQLite stores it now; Oracle will at Stage 6. Anything that keeps the
contract can be swapped in: `tests/test_knowledge_backend.py` is the suite
every backend must pass.
"""

from collections.abc import Mapping
from typing import Protocol, TypedDict

from architecture_agent.review_store import REVIEWED_FILES

Item = Mapping[str, object]  # anything with a stable "id"

# What a knowledge base holds, by kind: the sections and passages of the
# chapters, the items the owner reviews, and the owner's how-to notes.
KINDS = ("sections", "passages", *REVIEWED_FILES, "notes")

KnowledgeBase = dict[str, list[Item]]  # items by kind


class Hit(TypedDict):
    """A passage that matches a question."""

    id: str  # the passage's id
    score: float  # how close it is to the question: 1 is the same meaning
    section_id: str  # the section the passage was cut from


class Turn(TypedDict):
    """One question of a study session and the answer it got."""

    question: str
    answer: str
    cited_sections: list[str]  # section ids


class KnowledgeError(Exception):
    """A knowledge base a backend cannot store, such as two items with one id."""


def require_unique_ids(knowledge: KnowledgeBase) -> None:
    """Raise KnowledgeError naming an id that two items share."""
    seen: set[object] = set()
    for items in knowledge.values():
        for item in items:
            if item["id"] in seen:
                raise KnowledgeError(f"two items have the id {item['id']!r}")
            seen.add(item["id"])


class KnowledgeBackend(Protocol):
    def load(self, knowledge: KnowledgeBase) -> None:
        """Make this the whole knowledge base: whatever was stored before
        and is not in `knowledge` is gone. All or nothing: if it raises
        KnowledgeError, what was stored before is still there."""
        ...

    def get(self, item_id: str) -> Item | None:
        """The item with this stable id, or None if there is none."""
        ...

    def search(self, question: str, k: int) -> list[Hit]:
        """The k passages closest in meaning to the question, closest first."""
        ...

    def notes(self) -> list[Item]:
        """Every how-to note, in the order of their ids; none if none was loaded."""
        ...

    def concepts(self) -> list[Item]:
        """Every concept, in the order of their ids; none if none was loaded."""
        ...

    def cards(self) -> list[Item]:
        """Every style card and viewtype card, in the order of their ids; none if none was loaded."""
        ...

    def questions(self, chapter: str) -> list[Item]:
        """The chapter's discussion questions, in the order the chapter numbers them; none if none was loaded."""
        ...

    # Study sessions (episodic memory) are kept beside the knowledge base, not
    # in it: `load` replaces the knowledge base and leaves the sessions as they are.

    def save_turn(self, session: str, turn: Turn) -> None:
        """Add a turn at the end of the named session, which begins if it is new."""
        ...

    def turns(self, session: str) -> list[Turn]:
        """Every turn of the session, oldest first; none if nobody used the name."""
        ...

    def sessions(self) -> list[str]:
        """The names of the sessions, in the order they began."""
        ...
