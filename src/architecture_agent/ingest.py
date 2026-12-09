"""The `ingest` command: turn one book chapter into reviewed knowledge, step by step.

Each step writes one file under data/ingest/<chapter>/, so every stage can be
inspected on its own.
"""

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Callable, NamedTuple

from pypdf import PdfReader

from architecture_agent import config
from architecture_agent import step_files
from architecture_agent.browser_lines import header_title, is_browser_line
from architecture_agent.catalogue import (
    ChapterError,
    chapter_number,
    chapter_pdf,
    chapter_title_prefix,
)
from architecture_agent.chapter_end import (
    drop_further_reading,
    extract_checklist,
    extract_questions,
)
from architecture_agent.concepts import build_concepts
from architecture_agent.figures import FigureError, extract_figures
from architecture_agent.gateway import GatewayError, ModelGateway, gateway_from_environment
from architecture_agent.model import Concept, Page
from architecture_agent.passages import build_passages
from architecture_agent.quote_check import check_cards, check_concepts
from architecture_agent.review_page import write_review_page
from architecture_agent.review_store import (
    COMMITTED_KINDS,
    ReviewError,
    approved_output,
    item_states,
    load_review,
    reviewed_items,
)
from architecture_agent.sections import build_sections
from architecture_agent.style_cards import build_style_cards
from architecture_agent.viewtype_cards import build_viewtype_cards


def extract_raw(chapter: str) -> list[Page]:
    """Step 1: the text of every page, exactly as pypdf extracts it."""
    reader = PdfReader(chapter_pdf(chapter))
    return [
        {"page": number, "text": page.extract_text()}
        for number, page in enumerate(reader.pages, start=1)
    ]


# A word broken at the end of a line: "decompo-\nsition".
SPLIT_WORD = re.compile(r"(\w+)-\n(\w+)")

# A hyphenated word written on one line: "well-known".
HYPHENATED_WORD = re.compile(r"\w+-\w+")


def drop_browser_lines(text: str) -> str:
    lines = text.splitlines()
    return "\n".join(line for line in lines if not is_browser_line(line))


def clean(raw: list[Page]) -> list[Page]:
    """Step 2: drop browser lines and join words split across lines."""
    texts = [drop_browser_lines(page["text"]) for page in raw]

    # Hyphenated words the chapter writes on one line are real hyphens.
    # Lower-cased, so "Hand-made" at a sentence start also protects "hand-made".
    real_hyphens = {word.lower() for word in HYPHENATED_WORD.findall("\n".join(texts))}

    def rejoin_split_word(match: re.Match) -> str:
        first, second = match.groups()
        hyphenated = f"{first}-{second}"
        if second[0].isupper() or hyphenated.lower() in real_hyphens:
            return hyphenated
        return first + second

    return [
        {"page": page["page"], "text": SPLIT_WORD.sub(rejoin_split_word, text)}
        for page, text in zip(raw, texts)
    ]


def write_output(folder: Path, name: str, content) -> None:
    """Write one step output: JSON for data, raw bytes for images."""
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(json.dumps(content, indent=2, ensure_ascii=False))


def read_output(folder: Path, name: str) -> list:
    path = folder / name
    if not path.exists():
        raise SystemExit(f"{path} is missing: run an earlier step first")
    return json.loads(path.read_text())


def figures_outputs(chapter: str, outputs: dict, gateway: ModelGateway) -> dict:
    """Step 4's files: the figures, the sections without their captions,
    and one image file per picture found."""
    step = extract_figures(chapter_pdf(chapter), outputs[step_files.SECTIONS])
    return {
        step_files.FIGURES: step.figures,
        step_files.SECTIONS_WITHOUT_CAPTIONS: step.sections,
        **step.images,
    }


def other_chapters_concepts(chapter: str) -> list[Concept]:
    """The concepts of every other chapter already ingested, in chapter-id order."""
    known = []
    for path in sorted((config.data_path() / "ingest").glob(f"*/{step_files.CONCEPTS}")):
        if path.parent.name != chapter:
            known += json.loads(path.read_text())
    return known


def approved_elsewhere(chapter: str) -> list[tuple[str, Concept]]:
    """The concepts other chapters had approved, for the review page, each
    with its chapter, in chapter-id order.

    Only approved ones: a concept another chapter has not approved may never
    reach the knowledge base, so there is nothing to compare with yet."""
    elsewhere = []
    for path in sorted((config.data_path() / "approved").glob("*.json")):
        if path.stem != chapter:
            for concept in json.loads(path.read_text())["concepts"]:
                elsewhere.append((path.stem, concept))
    return elsewhere


def structure_outputs(chapter: str, outputs: dict, gateway: ModelGateway) -> dict:
    """Step 7's files: what the model writes about the chapter."""
    sections = outputs[step_files.SECTIONS_WITHOUT_CAPTIONS]
    concepts = build_concepts(chapter, sections, other_chapters_concepts(chapter), gateway)
    return {
        step_files.VIEWTYPE_CARDS: build_viewtype_cards(chapter, sections, gateway),
        step_files.CARDS: build_style_cards(chapter, sections, gateway),
        step_files.CONCEPTS: concepts.concepts,
        step_files.DROPPED_CONCEPTS: concepts.dropped,
    }


def quote_check_outputs(chapter: str, outputs: dict, gateway: ModelGateway) -> dict:
    """Step 8's files: step 7's items, each quote marked passed or failed."""
    sections = outputs[step_files.SECTIONS_WITHOUT_CAPTIONS]
    return {
        step_files.CHECKED_VIEWTYPE_CARDS: check_cards(
            outputs[step_files.VIEWTYPE_CARDS], sections
        ),
        step_files.CHECKED_CARDS: check_cards(outputs[step_files.CARDS], sections),
        step_files.CHECKED_CONCEPTS: check_concepts(outputs[step_files.CONCEPTS], sections),
    }


def write_review_outputs(chapter: str, outputs: dict) -> Path:
    """From the step outputs and the owner's review file, which is only read:

    - the review page;
    - data/approved/<chapter>.json, every approved item, for later stages;
    - review/<chapter>.approved.json, the approved cards and concepts, to commit.

    Returns the page's path.
    """
    review = load_review(config.review_path(), chapter)
    approved = approved_output(outputs, review)
    write_output(config.data_path() / "approved", f"{chapter}.json", approved)
    committed = {kind: approved[kind] for kind in COMMITTED_KINDS}
    write_output(config.review_path(), f"{chapter}.approved.json", committed)
    states = item_states(reviewed_items(outputs), review)
    return write_review_page(
        chapter,
        outputs,
        states,
        review,
        approved_elsewhere(chapter),
        config.data_path() / "review",
    )


class Step(NamedTuple):
    json_files: tuple[str, ...]  # the JSON files it writes, read back by later runs
    run: Callable  # (chapter id, outputs so far, gateway) -> {file name: content}
    writes_images: bool = False  # also writes image files under images/


# In order. Every step receives the chapter id, the outputs of all the
# steps before it, keyed by file name, and the model gateway. Only the
# steps that need a model use the gateway.
STEPS = [
    Step(
        (step_files.RAW,),
        lambda chapter, outputs, gateway: {step_files.RAW: extract_raw(chapter)},
    ),
    Step(
        (step_files.CLEAN,),
        lambda chapter, outputs, gateway: {step_files.CLEAN: clean(outputs[step_files.RAW])},
    ),
    Step(
        (step_files.SECTIONS,),
        lambda chapter, outputs, gateway: {
            step_files.SECTIONS: drop_further_reading(
                build_sections(
                    chapter_number(chapter),
                    chapter_title_prefix(chapter),
                    outputs[step_files.CLEAN],
                    header_title(outputs[step_files.RAW]),
                )
            )
        },
    ),
    Step(
        (step_files.FIGURES, step_files.SECTIONS_WITHOUT_CAPTIONS),
        figures_outputs,
        writes_images=True,
    ),
    Step(
        (step_files.CHECKLIST, step_files.QUESTIONS),
        lambda chapter, outputs, gateway: {
            step_files.CHECKLIST: extract_checklist(
                chapter, outputs[step_files.SECTIONS_WITHOUT_CAPTIONS]
            ),
            step_files.QUESTIONS: extract_questions(
                chapter, outputs[step_files.SECTIONS_WITHOUT_CAPTIONS]
            ),
        },
    ),
    Step(
        (step_files.PASSAGES,),
        lambda chapter, outputs, gateway: {
            step_files.PASSAGES: build_passages(
                outputs[step_files.SECTIONS_WITHOUT_CAPTIONS]
            )
        },
    ),
    Step(
        (
            step_files.VIEWTYPE_CARDS,
            step_files.CARDS,
            step_files.CONCEPTS,
            step_files.DROPPED_CONCEPTS,
        ),
        structure_outputs,
    ),
    Step(
        (
            step_files.CHECKED_VIEWTYPE_CARDS,
            step_files.CHECKED_CARDS,
            step_files.CHECKED_CONCEPTS,
        ),
        quote_check_outputs,
    ),
]


def read_outputs(folder: Path, steps: list[Step]) -> dict:
    """The JSON files these steps wrote in an earlier run, keyed by file name."""
    return {name: read_output(folder, name) for step in steps for name in step.json_files}


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest one book chapter.")
    parser.add_argument("chapter", help="chapter id, e.g. ch02")
    parser.add_argument(
        "--from-step",
        type=int,
        choices=range(1, len(STEPS) + 1),
        default=1,
        help="re-run from this step, reusing the files of earlier steps",
    )
    args = parser.parse_args()
    folder = config.data_path() / "ingest" / args.chapter

    gateway = gateway_from_environment()

    # Steps before --from-step are not run again: their files are read back.
    outputs = read_outputs(folder, STEPS[: args.from_step - 1])

    for step in STEPS[args.from_step - 1 :]:
        if step.writes_images:
            # Images are never read back, so old ones would linger next to
            # the new ones: start from an empty folder.
            shutil.rmtree(folder / step_files.IMAGES, ignore_errors=True)
        try:
            produced = step.run(args.chapter, outputs, gateway)
        except (ChapterError, FigureError, GatewayError) as error:
            # Calls made before the error were still paid for: say so.
            print(gateway.summary())
            raise SystemExit(f"ingest: {error}")
        for name, content in produced.items():
            write_output(folder, name, content)
        outputs.update(produced)

    try:
        page = write_review_outputs(args.chapter, outputs)
    except ReviewError as error:
        raise SystemExit(f"ingest: {error}")

    print(f"{args.chapter}: steps {args.from_step}-{len(STEPS)} done -> {folder}")
    print(f"review page -> {page}")
    print(gateway.summary())
