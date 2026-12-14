"""The `load` command: put the reviewed chapters into the knowledge base.

    uv run load [chapter ...]

Without chapters, every chapter that is ingested is loaded. Items come only
from the approved output, with the owner's corrections applied. Sections and
passages have no verdict of their own, so they follow the Stage 1 rule: a
chapter with an item pending or changed is refused, and nothing is loaded.

Passages are embedded as they are loaded (see embedder.py), and a passage
longer than the model reads is warned about.

The owner's how-to notes (`notes/*.md`, see notes.py) are loaded too; a note
that cannot be used refuses the load.

A load replaces the whole knowledge base, so an item that is no longer
approved is gone afterwards. A concept that two chapters define loads once,
with each chapter's definition.
"""

import argparse
import sys

from architecture_agent import config, step_files
from architecture_agent.catalogue import CHAPTER_PREFIXES, ChapterError
from architecture_agent.embedder import Embedder, embedder_from_environment
from architecture_agent.ingest import STEPS, read_outputs
from architecture_agent.knowledge_base import Item, KnowledgeBase, KnowledgeError
from architecture_agent.notes import NoteError, read_notes
from architecture_agent.review_store import approved_output, load_review
from architecture_agent.sqlite_backend import SqliteBackend
from architecture_agent.whole_chapter import (
    ChapterNotReady,
    chapter_folder,
    load_chapter_sections,
)


def ingested_chapters() -> list[str]:
    """The chapters of the catalogue that have been ingested, in catalogue order."""
    return [
        chapter
        for chapter in CHAPTER_PREFIXES
        if (chapter_folder(chapter) / step_files.SECTIONS).exists()
    ]


def merge_concepts(by_chapter: dict[str, list[Item]]) -> list[Item]:
    """One concept for each id: {id, name, definitions}, where each chapter's
    definition keeps its synonyms, quote and the sections that chapter ties
    the concept to, in chapter order."""
    merged: dict[str, Item] = {}
    for chapter, concepts in by_chapter.items():
        for concept in concepts:
            definition = {
                "chapter": chapter,
                "synonyms": concept["synonyms"],
                "definition": concept["definition"],
                "sections": concept["sections"],
            }
            if concept["id"] in merged:
                merged[concept["id"]]["definitions"].append(definition)
            else:
                merged[concept["id"]] = {
                    "id": concept["id"],
                    "name": concept["name"],
                    "definitions": [definition],
                }
    return list(merged.values())


def build_knowledge(chapters: list[str]) -> KnowledgeBase:
    """The knowledge of these chapters. Refuses a chapter that is not ingested
    or whose review is not done."""
    knowledge: KnowledgeBase = {"sections": [], "passages": []}
    concepts: dict[str, list[Item]] = {}
    for chapter in chapters:
        knowledge["sections"] += load_chapter_sections(chapter)
        outputs = read_outputs(chapter_folder(chapter), STEPS)
        approved = approved_output(outputs, load_review(config.review_path(), chapter))
        knowledge["passages"] += outputs[step_files.PASSAGES]
        concepts[chapter] = approved.pop("concepts")
        for kind, items in approved.items():
            knowledge.setdefault(kind, []).extend(items)
    knowledge["concepts"] = merge_concepts(concepts)
    return knowledge


def warn_of_cut_passages(passages: list[Item], embedder: Embedder) -> None:
    """The model reads only its first max_tokens tokens: a longer passage is
    embedded without its end, so its end cannot be searched."""
    for passage in passages:
        tokens = embedder.count_tokens(str(passage["text"]))
        if tokens > embedder.max_tokens:
            print(
                f"warning: {passage['id']} has {tokens} tokens and the model reads"
                f" {embedder.max_tokens} tokens: the end is cut off",
                file=sys.stderr,
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Load reviewed chapters into the knowledge base.")
    parser.add_argument("chapters", nargs="*", help="chapter ids, e.g. ch02; default: every ingested chapter")
    args = parser.parse_args()

    chapters = args.chapters or ingested_chapters()
    if not chapters:
        raise SystemExit("load: no chapter is ingested: run `ingest <chapter>` first")
    try:
        knowledge = build_knowledge(chapters)
        knowledge["notes"] = read_notes()
    except (ChapterError, ChapterNotReady, NoteError) as error:
        raise SystemExit(f"load: {error}")
    embedder = embedder_from_environment()
    warn_of_cut_passages(knowledge["passages"], embedder)
    try:
        SqliteBackend(config.knowledge_path(), embedder).load(knowledge)
    except KnowledgeError as error:
        raise SystemExit(f"load: {error}")

    print(f"loaded {', '.join(chapters)} -> {config.knowledge_path()}")
    print(", ".join(f"{len(items)} {kind}" for kind, items in knowledge.items()))
