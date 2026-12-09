"""Tests for the sections of a part introduction (Part I), through `ingest`.

A part is numbered with a roman numeral: its title line reads "Part I. ..."
and its headings "I.1 ...", so its sections are section:I, section:I.1, ...
"""

import json

from conftest import write_fixture_pdf

# The title wraps on the page; the browser header holds it on one line.
PART1_HEADER = "12/1/26, 10:57 AM Part I. A Made-Up Part About Gardens | An Invented Book"
PART1_FOOTER = "https://example.com/library/view/invented-book/part01.html {page}/1"
PART1_PAGES = [
    [
        "Part I. A Made-Up Part About",
        "Gardens",
        "This part introduces the garden chapters.",
        "I.1 Three Kinds of Garden",
        "Gardens come in three kinds.",
        # A heading that wraps: its title ends in "a", so the next line ends it.
        "I.2 A Guide for Explaining a",
        "Garden",
        "Each garden guide has the same outline:",
        # An outline box: numbered lines, not headings.
        "1. Overview. What the garden is.",
        "2. Element types, relation types, and properties.",
        # Ends in a small word but is followed by the next heading: a heading
        # is never joined to the title before it.
        "I.3 Examples Made of",
        "I.3.1 Roses",
        "The chapters show many gardens.",
    ],
]


def ingest_part1(workspace, run_ingest, concepts=()):
    write_fixture_pdf(
        workspace["sources"] / "Part I. A Made-Up Part _ An Invented Book.pdf",
        PART1_PAGES,
        PART1_HEADER,
        PART1_FOOTER,
    )
    script = json.loads(workspace["script"].read_text())
    script["concepts:part1"] = {
        "output": {"concepts": list(concepts)},
        "input_tokens": 100,
        "output_tokens": 10,
    }
    workspace["script"].write_text(json.dumps(script))
    return run_ingest("part1")


def read_sections(workspace) -> list[dict]:
    path = workspace["data"] / "ingest" / "part1" / "03_sections.json"
    return json.loads(path.read_text())


def test_part_sections_are_numbered_with_the_roman_numeral(workspace, run_ingest):
    result = ingest_part1(workspace, run_ingest)

    assert result.returncode == 0, result.stderr
    tree = [
        (section["id"], section["title"], section["parent_id"])
        for section in read_sections(workspace)
    ]
    assert tree == [
        ("section:I", "A Made-Up Part About Gardens", None),
        ("section:I.1", "Three Kinds of Garden", "section:I"),
        ("section:I.2", "A Guide for Explaining a Garden", "section:I"),
        ("section:I.3", "Examples Made of", "section:I"),
        ("section:I.3.1", "Roses", "section:I.3"),
    ]


def test_numbered_lines_in_a_part_stay_in_the_text(workspace, run_ingest):
    ingest_part1(workspace, run_ingest)

    by_id = {section["id"]: section for section in read_sections(workspace)}
    assert by_id["section:I"]["text"] == "This part introduces the garden chapters."
    assert by_id["section:I.2"]["text"].startswith("Each garden guide")
    assert by_id["section:I.2"]["text"].endswith(
        "1. Overview. What the garden is.\n"
        "2. Element types, relation types, and properties."
    )


def test_a_quote_after_a_numbered_term_gets_the_term_back(workspace, run_ingest):
    # The book defines terms in numbered lists: "1. Overview. What the garden
    # is." The model quotes the sentence after the term, which does not name
    # it; the term is put back at the start of the quote.
    overview = {
        "name": "overview",
        "synonyms": [],
        "definition": {
            "text": "What a garden is.",
            "quote": "What the garden is.",
            "section_id": "section:I.2",
        },
        "sections": ["section:I.2"],
    }
    ingest_part1(workspace, run_ingest, [overview])

    path = workspace["data"] / "ingest" / "part1" / "08_checked_concepts.json"
    [concept] = json.loads(path.read_text())
    assert concept["id"] == "concept:overview"
    assert concept["definition"]["quote"] == "Overview. What the garden is."
    assert concept["definition"]["check"] == "passed"
