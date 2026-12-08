"""The review store: the owner's verdicts on a chapter's items, and their states.

Each chapter has one review file, review/<chapter>.yaml, committed with the
code. It maps an item's stable id to the owner's verdict on it:

    concept:bed:
      verdict: corrected
      hash: 3f2a9c51d0e4
      corrections:
        definition.text: A patch of soil set apart for planting.

The hash is the item's content hash when the verdict was given, so the
store can tell whether the item changed since. `ingest` only ever reads
this file; the `review` command writes it.
"""

import copy
import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

import yaml

from architecture_agent import step_files
from architecture_agent.model import concept_id

Verdict = Literal["approved", "rejected", "corrected"]
VERDICTS: tuple[Verdict, ...] = ("approved", "rejected", "corrected")

# An item's review state, worked out from its verdict and its hash.
State = Literal["pending", "approved", "corrected", "rejected", "changed"]

# Any item with a stable id: a card, a concept, a figure...
Item = Mapping[str, object]


class Entry(TypedDict):
    verdict: Verdict
    hash: str  # the item's content hash when the verdict was given
    # Field path -> the owner's wording, e.g. "fields.purpose.text".
    corrections: NotRequired[dict[str, str]]


Review = dict[str, Entry]  # keyed by item id


class ReviewError(Exception):
    """A review file or a review command the store cannot make sense of."""


# The kinds of item the owner reviews, and the step file each comes from.
# Sections and passages are not reviewed item by item.
REVIEWED_FILES = {
    "viewtype_cards": step_files.CHECKED_VIEWTYPE_CARDS,
    "style_cards": step_files.CHECKED_CARDS,
    "concepts": step_files.CHECKED_CONCEPTS,
    "figures": step_files.FIGURES,
    "checklists": step_files.CHECKLIST,
    "questions": step_files.QUESTIONS,
}

# The kinds that may be committed: paraphrased, with short quotes. The
# others are the book's own text (captions, checklist entries, questions).
COMMITTED_KINDS = ("viewtype_cards", "style_cards", "concepts")


def reviewed_items(outputs: dict) -> dict[str, Item]:
    """Every item the owner reviews, keyed by id, from the step outputs."""
    return {
        item["id"]: item for name in REVIEWED_FILES.values() for item in outputs[name]
    }


def content_hash(item: Item) -> str:
    """A short fingerprint of an item's content: it changes when any of it does."""
    canonical = json.dumps(item, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]


def review_file(review_folder: Path, chapter: str) -> Path:
    return review_folder / f"{chapter}.yaml"


def load_review(review_folder: Path, chapter: str) -> Review:
    """The chapter's verdicts; none if the owner has not reviewed it yet."""
    path = review_file(review_folder, chapter)
    if not path.exists():
        return {}
    review = yaml.safe_load(path.read_text()) or {}
    for item_id, entry in review.items():
        if not isinstance(entry, dict):
            raise ReviewError(f"{path}: {item_id} needs a verdict and a hash below it")
        if entry.get("verdict") not in VERDICTS:
            raise ReviewError(
                f"{path}: {item_id} has verdict {entry.get('verdict')!r};"
                f" use one of {', '.join(VERDICTS)}"
            )
    return review


def item_state(item: Item, entry: Entry | None) -> State:
    """Pending without a verdict; changed if the item is not what was judged."""
    if entry is None:
        return "pending"
    if entry.get("hash") != content_hash(item):
        return "changed"
    return entry["verdict"]


def item_states(items: dict[str, Item], review: Review) -> dict[str, State]:
    return {item_id: item_state(item, review.get(item_id)) for item_id, item in items.items()}


def save_review(review_folder: Path, chapter: str, review: Review) -> None:
    """Write the verdicts back, sorted by id so the file diffs cleanly."""
    review_folder.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(review, sort_keys=True, allow_unicode=True, width=88)
    review_file(review_folder, chapter).write_text(text)


def find_item(items: dict[str, Item], item_id: str) -> Item:
    if item_id not in items:
        raise ReviewError(f"no item {item_id!r} in this chapter's step files")
    return items[item_id]


def corrections_of(review: Review, item_id: str) -> dict[str, str]:
    """The owner's corrections of an item so far; none if it has no verdict."""
    entry = review.get(item_id)
    return entry.get("corrections", {}) if entry else {}


def judge(review: Review, items: dict[str, Item], item_id: str, verdict: Verdict) -> None:
    """Record an approval or a rejection of the item as it is now.

    Approving an item that has corrections keeps them, so it stays corrected.
    Each must still name a text field of the item, or the approval is refused.
    """
    item = find_item(items, item_id)
    corrections = corrections_of(review, item_id)
    if verdict == "approved" and corrections:
        with_corrections(item, corrections)  # raises if one no longer fits
        verdict = "corrected"
    entry: Entry = {"verdict": verdict, "hash": content_hash(item)}
    if corrections:
        entry["corrections"] = corrections
    review[item_id] = entry


def is_approved(state: State) -> bool:
    """Approved means the verdict is approved or corrected, and the item has
    not changed since."""
    return state in ("approved", "corrected")


def approved_output(outputs: dict, review: Review) -> dict[str, list[Item]]:
    """The only items anything downstream may read, by kind."""
    approved = {
        kind: [
            with_corrections(item, review[item["id"]].get("corrections", {}))
            for item in outputs[name]
            if is_approved(item_state(item, review.get(item["id"])))
        ]
        for kind, name in REVIEWED_FILES.items()
    }
    approved["concepts"] = [with_id_of_its_name(c) for c in approved["concepts"]]
    return approved


def with_id_of_its_name(concept: Item) -> Item:
    """A concept's id comes from its name. If the owner corrected the name,
    to tell it apart from another chapter's concept of the same name, it
    gets the new name's id. The review file keeps the id the pipeline gave."""
    return {**concept, "id": concept_id(str(concept["name"]))}


def key_in(container: Any, key: str) -> str | int | None:
    """How to look a path's key up in a dict (the key) or a list (a position).
    None if the container holds no such field."""
    if isinstance(container, dict) and key in container:
        return key
    if isinstance(container, list) and key.isdigit() and int(key) < len(container):
        return int(key)
    return None


def field_parent(item: Item, item_id: str, path: str) -> tuple[Any, str | int]:
    """The dict or list that holds the field a correction names, and its key.

    A path is the field's keys joined by dots: "definition.text",
    "fields.purpose.text", "entries.2" (list positions count from 0).
    Only text fields can be corrected.
    """
    *parents, last = path.split(".")
    container: Any = item
    for key in parents:
        found = key_in(container, key)
        if found is None:
            raise ReviewError(f"{item_id} has no field {path!r}")
        container = container[found]
    found = key_in(container, last)
    if found is None:
        raise ReviewError(f"{item_id} has no field {path!r}")
    if not isinstance(container[found], str):
        raise ReviewError(f"{item_id}'s field {path!r} is not text: correct the text in it")
    return container, found


def with_corrections(item: Item, corrections: dict[str, str]) -> Item:
    """A copy of the item with the owner's wording in place of the extracted one."""
    corrected = copy.deepcopy(dict(item))
    for path, text in corrections.items():
        parent, key = field_parent(corrected, str(item["id"]), path)
        parent[key] = text
    return corrected


def correct(review: Review, items: dict[str, Item], item_id: str, path: str, text: str) -> None:
    """Record the owner's wording for one field. The item counts as corrected,
    judged as it is now; earlier corrections of other fields are kept."""
    item = find_item(items, item_id)
    field_parent(item, item_id, path)  # the field must exist before it is corrected
    corrections = {**corrections_of(review, item_id), path: text}
    review[item_id] = {
        "verdict": "corrected",
        "hash": content_hash(item),
        "corrections": corrections,
    }
