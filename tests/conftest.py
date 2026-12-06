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
PAGES = [
    [
        "2. A Made-Up Chapter",
        "This invented chapter talks about a well-known garden.",
        "The gardener waters every flower-",
        "pot before breakfast.",
        "Hand-made tools hang on the wall.",
    ],
    [
        "The garden also has a sub-",
        "system of pipes, and a sub-system of paths.",
        "Every hand-",
        "made tool is old. A path leads to the Potting-",
        "Shed door.",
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
