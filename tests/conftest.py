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
        "2.5 For Further Reading",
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


def write_fixture_pdf(path: Path) -> None:
    """Write PAGES to a PDF, with the browser header and footer and the
    margin icon on every page."""
    pdf = FPDF()
    pdf.core_fonts_encoding = "cp1252"  # has the book's bullet, "\u2022"
    pdf.set_font("Helvetica", size=11)
    for number, items in enumerate(PAGES, start=1):
        pdf.add_page()
        write_line(pdf, HEADER)
        write_picture(pdf, ICON)
        for item in items:
            if isinstance(item, Caption):
                write_caption(pdf, item)
            elif isinstance(item, Picture):
                write_picture(pdf, item)
            else:
                write_line(pdf, item)
        write_line(pdf, FOOTER.format(page=number))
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

# Replies keyed by the task ingestion names when it asks; each one says
# what tokens it pretends to have used, so its cost is known.
SCRIPT = {
    "style:2.1": {"output": HEDGE_CARD, "input_tokens": 1200, "output_tokens": 300},
}


@pytest.fixture
def workspace(tmp_path: Path) -> dict[str, Path]:
    """A sources folder holding the fake Chapter 2, an empty data folder,
    and the script the stand-in model answers from."""
    sources = tmp_path / "sources"
    sources.mkdir()
    write_fixture_pdf(sources / "2. A Made-Up Chapter _ An Invented Book.pdf")
    script = tmp_path / "script.json"
    script.write_text(json.dumps(SCRIPT))
    return {"sources": sources, "data": tmp_path / "data", "script": script}


def without_credentials(env) -> dict[str, str]:
    return {name: value for name, value in env.items() if not name.startswith("ANTHROPIC_")}


@pytest.fixture
def run_ingest(workspace):
    """Run the real `ingest` command against the workspace, like a user would.

    The model is the scripted responder, and no credential reaches the
    command: a test can never call the real API.
    """

    def run(*args: str) -> subprocess.CompletedProcess:
        env = {
            **without_credentials(os.environ),
            "ARCH_AGENT_SOURCES": str(workspace["sources"]),
            "ARCH_AGENT_DATA": str(workspace["data"]),
            "ARCH_AGENT_SCRIPT": str(workspace["script"]),
        }
        ingest = Path(sys.executable).parent / "ingest"
        return subprocess.run(
            [str(ingest), *args], env=env, capture_output=True, text=True
        )

    return run
