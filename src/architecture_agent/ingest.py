"""The `ingest` command: turn one book chapter into reviewed knowledge, step by step.

Each step writes one file under data/ingest/<chapter>/, so every stage can be
inspected on its own.
"""

import argparse
import json
import re
from pathlib import Path
from typing import Callable, NamedTuple

from pypdf import PdfReader

from architecture_agent import config
from architecture_agent.catalogue import ChapterError, chapter_number, chapter_pdf
from architecture_agent.model import Page
from architecture_agent.review_page import write_review_page
from architecture_agent.sections import build_sections


def extract_raw(chapter: str) -> list[Page]:
    """Step 1: the text of every page, exactly as pypdf extracts it."""
    reader = PdfReader(chapter_pdf(chapter))
    return [
        {"page": number, "text": page.extract_text()}
        for number, page in enumerate(reader.pages, start=1)
    ]


# The browser printed a header and a footer on every page, e.g.
#   "12/1/26, 10:55 AM 2. A Tour of Some Module Styles | Documenting ..."
#   "https://learning.oreilly.com/library/view/.../ch02.html 6/73"
BROWSER_LINE = re.compile(
    r"^\d{1,2}/\d{1,2}/\d{2}, \d{1,2}:\d{2} [AP]M "  # header: date, time, title
    r"|^https?://\S+ \d+/\d+$"  # footer: url, page n/total
)

# A word broken at the end of a line: "decompo-\nsition".
SPLIT_WORD = re.compile(r"(\w+)-\n(\w+)")

# A hyphenated word written on one line: "well-known".
HYPHENATED_WORD = re.compile(r"\w+-\w+")


def drop_browser_lines(text: str) -> str:
    lines = text.splitlines()
    return "\n".join(line for line in lines if not BROWSER_LINE.match(line))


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


def write_step(folder: Path, name: str, content: list) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(content, indent=2, ensure_ascii=False))


def read_step(folder: Path, name: str) -> list:
    path = folder / name
    if not path.exists():
        raise SystemExit(f"{path} is missing: run an earlier step first")
    return json.loads(path.read_text())


class Step(NamedTuple):
    file: str  # what the step writes under data/ingest/<chapter>/
    run: Callable  # (chapter id, previous step's output) -> this step's output


SECTIONS_FILE = "03_sections.json"

# In order. Every step receives the chapter id and the output of the step
# before it (None for step 1).
STEPS = [
    Step("01_raw.json", lambda chapter, _: extract_raw(chapter)),
    Step("02_clean.json", lambda _, raw: clean(raw)),
    Step(
        SECTIONS_FILE,
        lambda chapter, pages: build_sections(chapter_number(chapter), pages),
    ),
]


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

    # Starting later than step 1 means picking up the file the previous
    # step wrote last time.
    if args.from_step == 1:
        output = None
    else:
        output = read_step(folder, STEPS[args.from_step - 2].file)

    for step in STEPS[args.from_step - 1 :]:
        try:
            output = step.run(args.chapter, output)
        except ChapterError as error:
            raise SystemExit(f"ingest: {error}")
        write_step(folder, step.file, output)

    sections = read_step(folder, SECTIONS_FILE)
    review = write_review_page(args.chapter, sections, config.data_path() / "review")

    print(f"{args.chapter}: steps {args.from_step}-{len(STEPS)} done -> {folder}")
    print(f"review page -> {review}")
