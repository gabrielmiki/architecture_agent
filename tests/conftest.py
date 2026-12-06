"""Shared test setup: a made-up chapter PDF that looks like the book's pages.

No book text is used. The fixture copies only the *shape* of a book page:
a browser header line, a browser footer line, words split across two lines,
and genuinely hyphenated words (also split, also capitalised).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fpdf import FPDF

HEADER = "12/1/26, 10:55 AM 2. A Made-Up Chapter | An Invented Book"
FOOTER = "https://example.com/library/view/invented-book/ch02.html {page}/2"

# Each page is a list of body lines, written in order.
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
        "2.1.2 Elements, Relations, and Properties",
        "Its elements are bushes, planted in a row.",
        "2.1.3 What the Hedge Style Is For",
        "A hedge keeps the goats out.",
        "2.1.4 Notations for the Hedge Style",
        "Draw a hedge as a green line. Figure",
        "2.2 shows the hedge from above.",
        "2.1.5 Relation to Other Styles",
        "A hedge is a thin kind of wall.",
        "2.1.6 Examples Using the Hedge Style",
        "The garden has one hedge, by the gate:",
        "1. Trim the hedge in spring.",
        "2. Water the roots in summer.",
        "2.2 Pond Style",
        "A pond holds the rain.",
    ],
    [
        "The garden also has a sub-",
        "system of pipes, and a sub-system of paths.",
        "Every hand-",
        "made tool is old. A path leads to the Potting-",
        "Shed door. Its water comes from the hedge; see Section",
        "2.1 Hedge Style for its roots.",
        "2.3 Summary Checklist",
        "Nothing here comes from a real book.",
    ],
]


def write_fixture_pdf(path: Path) -> None:
    """Write PAGES to a PDF, with the browser header and footer on every page."""
    pdf = FPDF()
    pdf.set_font("Helvetica", size=11)
    for number, lines in enumerate(PAGES, start=1):
        pdf.add_page()
        pdf.cell(text=HEADER, new_x="LMARGIN", new_y="NEXT")
        for line in lines:
            pdf.cell(text=line, new_x="LMARGIN", new_y="NEXT")
        pdf.cell(text=FOOTER.format(page=number), new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


@pytest.fixture
def workspace(tmp_path: Path) -> dict[str, Path]:
    """A sources folder holding the fake Chapter 2, and an empty data folder."""
    sources = tmp_path / "sources"
    sources.mkdir()
    write_fixture_pdf(sources / "2. A Made-Up Chapter _ An Invented Book.pdf")
    return {"sources": sources, "data": tmp_path / "data"}


@pytest.fixture
def run_ingest(workspace):
    """Run the real `ingest` command against the workspace, like a user would."""

    def run(*args: str) -> subprocess.CompletedProcess:
        env = {
            **os.environ,
            "ARCH_AGENT_SOURCES": str(workspace["sources"]),
            "ARCH_AGENT_DATA": str(workspace["data"]),
        }
        ingest = Path(sys.executable).parent / "ingest"
        return subprocess.run(
            [str(ingest), *args], env=env, capture_output=True, text=True
        )

    return run
