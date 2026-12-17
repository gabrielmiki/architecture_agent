"""Shared test setup: a made-up chapter PDF that looks like the book's pages.

No book text is used. The fixture copies only the *shape* of a book page:
a browser header line, a browser footer line, words split across two lines,
genuinely hyphenated words (also split, also capitalised), captions with a
bold "Figure 2.N" label, the pictures they describe, and a small margin icon
repeated on every page.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest
from fpdf import FPDF
from PIL import Image

from architecture_agent.review_store import REVIEWED_FILES

HEADER = "12/1/26, 10:55 AM 2. A Made-Up Chapter | An Invented Book"
FOOTER = "https://example.com/library/view/invented-book/ch02.html {page}/3"

class Caption(NamedTuple):
    label: str  # set in bold, like the book: "Figure 2.1"
    lines: list[str]  # the first goes on the label's line, the rest below it


class Picture(NamedTuple):
    width: int  # in pixels
    height: int
    colour: str  # each picture has its own colour, so each is unique


# A margin icon: small, and the same image on every page.
ICON = Picture(30, 30, "grey")

# Each page is a list of items, written in order: a body line (a string),
# a Caption, or a Picture. The figures test the matching rules:
#   Figure 2.1  a two-line caption, its picture right below it
#   Figure 2.2  caption at the end of page 1, picture at the top of page 2
#   Figure 2.3  the next caption comes before any picture: unmatched; its
#               first line ends in a broken word, which is left in the text
#   Figure 2.4  its picture comes right after it
#   Figure 2.5  no picture before the next heading: it stays unmatched, and
#               the uncaptioned picture after the heading is never given to it
#   Table 2.1   tables are captioned pictures too
# "Figure 2.4 and 2.1.3" names figure 2.4 and section 2.1.3, not figure 2.1.
#
# The chapter closes like the book's chapters do: a summary checklist of
# bullets (continued on page 3, entries wrapped over two lines), numbered
# discussion questions, and a further-reading section that must be dropped.
# "2010. Count ..." starts like a question but is the wrapped end of
# question 2: only the next number in order starts a new question.
#
# Two sections are long enough to test passages:
#   2.1.2  a short sentence, then one sentence of more than 90 words
#   2.1.3  more than 90 words of sentences that wrap across lines, with
#          two bullets (the first without a full stop)
#
# 2.1.4 ends in "self-/explaining", which the cleaner joins to
# "selfexplaining": a quote that writes the hyphen must still pass.

# 2.5 Garden Views follows the template of a viewtype (overview; elements,
# relations, and properties; what it is for; notations; relation to other
# views). In the book a viewtype is a whole chapter (Ch 1 is the module
# viewtype); Chapter 2 has none, so the fixture puts a small one here.
#
# Two sentences define a term: "A hedge is ..." (2.1.1) and "A bed is ..."
# (2.5.2). They are the fixture's concepts.
#
# The headings copy the book's numbering, including the six-subsection
# template of a style. Two lines only look like headings:
#   "2.2 shows ..."  a figure reference wrapped onto a new line (lower case)
#   "2. Water ..."   an item of a numbered list (a dot after the number)
#   "2.1 Hedge ..."  a wrapped cross-reference: it looks exactly like a
#                    heading, but 2.1 cannot follow 2.2, so it stays text
PAGES = [
    [
        "2. A Made-Up Chapter",
        "This invented chapter talks about a well-known garden.",
        "The gardener waters every flower-",
        "pot before breakfast.",
        "Hand-made tools hang on the wall.",
        "2.1 Hedge Style",
        "2.1.1 Overview",
        "A hedge is a row of bushes.",
        Caption("Figure 2.1", ["A hedge seen from the side, with all of its", "bushes in one row"]),
        Picture(120, 80, "red"),
        "2.1.2 Elements, Relations, and Properties",
        "Its elements are bushes, planted in a row.",
        "Each bush has a height, a width, a colour, a smell, an age, a planter, a",
        "watering day, a pruning day, a favourite bird, a number of thorns, a kind of",
        "leaf, a kind of flower, a kind of berry, a list of pests, a list of cures, a",
        "note about the soil, a note about the light, a note about the wind, a note",
        "about the frost, a name the children gave it, a name the gardener uses, and",
        "a place in the row that never changes, even when the bush beside it dies and",
        "a new one is planted in its place.",
        "2.1.3 What the Hedge Style Is For",
        "A hedge keeps the goats out. The gardener lists its other uses:",
        "• It shades the bench",
        "• It fences in the hens.",
        "It also keeps the wind off the young beans in the vegetable",
        "beds behind it. Birds build their nests deep inside it, where the cats",
        "cannot reach them. In winter the bare branches still slow the snow as",
        "it drifts across the lawn. Nobody has ever counted how many bushes it",
        "holds, and nobody wants to start now. Its roots hold the bank of the",
        "ditch together when the autumn rain comes.",
        "2.1.4 Notations for the Hedge Style",
        "Draw a hedge as a green line. Figure",
        "2.2 shows the hedge from above. The line is self-",
        "explaining.",
        "2.1.5 Relation to Other Styles",
        "A hedge is a thin kind of wall.",
        "Figure 2.4 and 2.1.3 show other walls.",
        "2.1.6 Examples Using the Hedge Style",
        "The garden has one hedge, by the gate:",
        "1. Trim the hedge in spring.",
        "2. Water the roots in summer.",
        "2.2 Pond Style",
        "A pond holds the rain.",
        Caption("Figure 2.2", ["The pond after a storm"]),
    ],
    [
        Picture(120, 80, "blue"),
        "The garden also has a sub-",
        "system of pipes, and a sub-system of paths.",
        "Every hand-",
        "made tool is old. A path leads to the Potting-",
        "Shed door. Its water comes from the hedge; see Section",
        "2.1 Hedge Style for its roots.",
        "Figures 2.1 and 2.2 show the garden from the gate.",
        Caption("Figure 2.3", ["A path that has lost its pic-", "ture, near the gate"]),
        Caption("Figure 2.4", ["A wall of stones"]),
        Picture(120, 80, "purple"),
        Caption("Figure 2.5", ["A gate with no picture"]),
        "2.3 Summary Checklist",
        Picture(120, 80, "green"),
        "Nothing here comes from a real book.",
        Caption("Table 2.1", ["The garden in short"]),
        Picture(100, 60, "yellow"),
    ],
    [
        "\u2022 A hedge keeps the goats out and is drawn",
        "as a green line.",
        "\u2022 A pond holds the rain.",
        "2.4 Discussion Questions",
        "1. Why would a garden need a hedge if it",
        "has no goats?",
        "2. How many bushes were planted in",
        "2010. Count them twice.",
        "3. Draw the garden from above.",
        "2.5 Garden Views",
        "2.5.1 Overview",
        "A garden view shows the garden from one side.",
        "2.5.2 Elements, Relations, and Properties of Garden Views",
        "A bed is a patch of soil set apart for planting.",
        "Beds are joined by paths.",
        "2.5.3 What Garden Views Are For",
        "Garden views help the gardener plan the seasons.",
        "2.5.4 Notations for Garden Views",
        "Draw each bed as a brown box.",
        "2.5.5 Relation to Other Views",
        "A garden view and a hedge view can share one sheet.",
        "2.6 For Further Reading",
        "An invented gardener wrote about hedges (Gardener 1999).",
    ],
]


def write_line(pdf: FPDF, text: str) -> None:
    pdf.cell(text=text, new_x="LMARGIN", new_y="NEXT")


def write_caption(pdf: FPDF, caption: Caption) -> None:
    """The label in bold, then the caption text in the normal font."""
    first, *rest = caption.lines
    pdf.set_font(style="B")
    pdf.cell(text=caption.label)
    pdf.set_font(style="")
    write_line(pdf, " " + first)
    for line in rest:
        write_line(pdf, line)


def write_picture(pdf: FPDF, picture: Picture) -> None:
    image = Image.new("RGB", (picture.width, picture.height), picture.colour)
    pdf.image(image, w=picture.width / 3)  # width on the page, in mm


# A second, smaller chapter, so concepts can be merged across chapters. It
# defines "hedgerow", which Chapter 2's concepts list as a synonym of
# "hedge", and "lawn", which is new.
CH01_HEADER = "12/1/26, 10:56 AM 1. Another Made-Up Chapter | An Invented Book"
CH01_FOOTER = "https://example.com/library/view/invented-book/ch01.html {page}/1"
CH01_PAGES = [
    [
        "1. Another Made-Up Chapter",
        "This chapter is invented too.",
        "1.1 Hedgerows",
        "A hedgerow is a hedge along the edge of a field.",
        "1.2 Lawns",
        "A lawn is a patch of short grass.",
    ],
]


def write_fixture_pdf(
    path: Path, pages: list = PAGES, header: str = HEADER, footer: str = FOOTER
) -> None:
    """Write the pages to a PDF, with the browser header and footer and the
    margin icon on every page."""
    pdf = FPDF()
    pdf.core_fonts_encoding = "cp1252"  # has the book's bullet, "\u2022"
    pdf.set_font("Helvetica", size=11)
    for number, items in enumerate(pages, start=1):
        pdf.add_page()
        write_line(pdf, header)
        write_picture(pdf, ICON)
        for item in items:
            if isinstance(item, Caption):
                write_caption(pdf, item)
            elif isinstance(item, Picture):
                write_picture(pdf, item)
            else:
                write_line(pdf, item)
        write_line(pdf, footer.format(page=number))
    pdf.output(str(path))


def field(text: str, quote: str, number: str) -> dict:
    return {"text": text, "quote": quote, "section_id": f"section:{number}"}


# What the scripted responder answers when ingestion asks for the Hedge
# Style's card. Every quote is in its section except the last, which is
# invented on purpose. Two quotes test the checker's normalising:
#   properties  crosses a line break ("a kind of / leaf")
#   notations   writes "self-explaining", which the cleaner joined
HEDGE_CARD = {
    "elements": field("Bushes.", "Its elements are bushes", "2.1.2"),
    "relations": field("Bushes stand side by side.", "planted in a row", "2.1.2"),
    "properties": field(
        "Many details per bush.", "a number of thorns, a kind of leaf", "2.1.2"
    ),
    "purpose": field("Keeping goats out.", "A hedge keeps the goats out.", "2.1.3"),
    "notations": field(
        "A green line.", "The line is self-explaining.", "2.1.4"
    ),
    "relation_to_other_styles": field(
        "A kind of fence.", "A hedge is the oldest kind of fence.", "2.1.5"
    ),
}

# The viewtype card of 2.5 Garden Views. Every quote is in its section.
GARDEN_VIEWTYPE_CARD = {
    "elements": field("Beds.", "A bed is a patch of soil", "2.5.2"),
    "relations": field("Paths join beds.", "Beds are joined by paths.", "2.5.2"),
    "properties": field("None are named.", "set apart for planting", "2.5.2"),
    "purpose": field(
        "Planning.", "Garden views help the gardener plan the seasons.", "2.5.3"
    ),
    "notations": field("Brown boxes.", "Draw each bed as a brown box.", "2.5.4"),
    "relation_to_other_views": field(
        "Shares a sheet with hedge views.",
        "A garden view and a hedge view can share one sheet.",
        "2.5.5",
    ),
}

def concept(name, synonyms, text, quote, number, sections) -> dict:
    return {
        "name": name,
        "synonyms": synonyms,
        "definition": field(text, quote, number),
        "sections": [f"section:{n}" for n in sections],
    }


# The concepts the model proposes for Chapter 2:
#   hedge     defined in 2.1.1
#   hedgerow  the same term under another name: merged into "hedge"
#   bed       defined in 2.5.2
#   pond      its quote is invented: kept, and its check fails
#   wall      2.1.3 does not define it, and its quote does not even name it:
#             a definition names what it defines, so it is dropped
CH02_CONCEPTS = {
    "concepts": [
        concept("hedge", [], "A row of bushes.", "A hedge is a row of bushes.", "2.1.1", ["2.1.1", "2.1.3"]),
        concept(
            "hedgerow", ["hedge"], "Bushes in a row.", "A hedge is a row of bushes.", "2.1.1", ["2.1.1", "2.1.5"]
        ),
        concept(
            "bed",
            ["garden bed"],
            "Soil kept for planting.",
            "A bed is a patch of soil set apart for planting.",
            "2.5.2",
            ["2.5.2"],
        ),
        concept("pond", [], "Water in the garden.", "A pond is a hole full of water.", "2.2", ["2.2"]),
        concept("wall", [], "What keeps goats out.", "A hedge keeps the goats out.", "2.1.3", ["2.1.3"]),
    ]
}

# The concepts the model proposes for Chapter 1. "hedgerow" is Chapter 2's
# "hedge" under another name: the chapter calls it "hedge" too.
CH01_CONCEPTS = {
    "concepts": [
        concept(
            "hedgerow",
            ["hedgerows", "hedge"],
            "A hedge by a field.",
            "A hedgerow is a hedge along the edge of a field.",
            "1.1",
            ["1.1"],
        ),
        concept("lawn", [], "Short grass.", "A lawn is a patch of short grass.", "1.2", ["1.2"]),
    ]
}

# Replies keyed by the task ingestion names when it asks; each one says
# what tokens it pretends to have used, so its cost is known.
SCRIPT = {
    "style:2.1": {"output": HEDGE_CARD, "input_tokens": 1200, "output_tokens": 300},
    "viewtype:module": {
        "output": GARDEN_VIEWTYPE_CARD,
        "input_tokens": 800,
        "output_tokens": 200,
    },
    "concepts:ch02": {"output": CH02_CONCEPTS, "input_tokens": 3000, "output_tokens": 400},
    "concepts:ch01": {"output": CH01_CONCEPTS, "input_tokens": 500, "output_tokens": 100},
}


@pytest.fixture
def workspace(tmp_path: Path) -> dict[str, Path]:
    """A sources folder holding the fake Chapter 2, an empty data folder,
    and the script the stand-in model answers from."""
    sources = tmp_path / "sources"
    sources.mkdir()
    write_fixture_pdf(sources / "2. A Made-Up Chapter _ An Invented Book.pdf")
    write_fixture_pdf(
        sources / "1. Another Made-Up Chapter _ An Invented Book.pdf",
        CH01_PAGES,
        CH01_HEADER,
        CH01_FOOTER,
    )
    script = tmp_path / "script.json"
    script.write_text(json.dumps(SCRIPT))
    return {
        "sources": sources,
        "data": tmp_path / "data",
        "script": script,
        "review": tmp_path / "review",  # stands in for the repo's review/ folder
        "notes": tmp_path / "notes",  # stands in for the repo's notes/ folder
        "skills": tmp_path / "skills",  # stands in for the repo's skills/ folder
    }


def without_credentials(env) -> dict[str, str]:
    return {name: value for name, value in env.items() if not name.startswith("ANTHROPIC_")}


def command_runner(workspace, name: str, **extra_env: str):
    """Run one of the project's real commands against the workspace, like a
    user would.

    The model is the scripted responder, and no credential reaches the
    command: a test can never call the real API. The embedder is the
    stand-in, so a test can never download the real model's weights.
    """

    def run(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
        env = {
            **without_credentials(os.environ),
            "ARCH_AGENT_SOURCES": str(workspace["sources"]),
            "ARCH_AGENT_DATA": str(workspace["data"]),
            "ARCH_AGENT_SCRIPT": str(workspace["script"]),
            "ARCH_AGENT_REVIEW": str(workspace["review"]),
            "ARCH_AGENT_NOTES": str(workspace["notes"]),
            "ARCH_AGENT_SKILLS": str(workspace["skills"]),
            "ARCH_AGENT_EMBEDDER": "words",  # the real model needs a download
            **extra_env,
        }
        command = Path(sys.executable).parent / name
        return subprocess.run(
            [str(command), *args], env=env, capture_output=True, text=True, input=stdin
        )

    return run


@pytest.fixture
def run_ingest(workspace):
    return command_runner(workspace, "ingest")


@pytest.fixture
def run_review(workspace):
    return command_runner(workspace, "review")


@pytest.fixture
def run_ask(workspace):
    return command_runner(workspace, "ask")


@pytest.fixture
def command_runner_for(workspace):
    """`command_runner_for("evaluate", ARCH_AGENT_EVAL=...)`: a real command
    with extra settings."""
    return lambda name, **extra_env: command_runner(workspace, name, **extra_env)


def script_answer(workspace, answer: str, cited: list[str]) -> None:
    """Make the scripted model answer the question with these words and
    citations, pretending to use 900 input and 120 output tokens."""
    script = json.loads(workspace["script"].read_text())
    script["ask"] = {
        "output": {"answer": answer, "cited_sections": cited},
        "input_tokens": 900,
        "output_tokens": 120,
    }
    workspace["script"].write_text(json.dumps(script))


def approve_everything(workspace, run_review, chapter: str = "ch02") -> None:
    """Ingest the chapter and approve every item of its review."""
    folder = workspace["data"] / "ingest" / chapter
    ids = [
        item["id"]
        for name in REVIEWED_FILES.values()
        for item in json.loads((folder / name).read_text())
    ]
    result = run_review(chapter, "approve", *ids)
    assert result.returncode == 0, result.stderr


@pytest.fixture
def loaded(workspace, run_ingest, run_review, command_runner_for):
    """Both chapters ingested, approved and loaded into the knowledge base."""
    for chapter in ("ch02", "ch01"):
        assert run_ingest(chapter).returncode == 0
        approve_everything(workspace, run_review, chapter)
    result = command_runner_for("load")()
    assert result.returncode == 0, result.stderr


@pytest.fixture
def backend(workspace, loaded):
    from architecture_agent.embedder import WordBagEmbedder
    from architecture_agent.sqlite_backend import SqliteBackend

    return SqliteBackend(workspace["data"] / "knowledge.sqlite", WordBagEmbedder())
