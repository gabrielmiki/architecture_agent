"""Tests for the lists that close a chapter, through the `ingest` command:
the summary checklist, the discussion questions, and further reading."""

import json


def ingest_folder(workspace):
    return workspace["data"] / "ingest" / "ch02"


def read_step_file(workspace, name: str):
    return json.loads((ingest_folder(workspace) / name).read_text())


def test_further_reading_is_dropped_from_every_structured_output(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    # Steps 1 and 2 keep each page's text whole, so they still hold it.
    # From the section tree on, it is gone: from every step file and the page.
    structured = [
        path
        for path in ingest_folder(workspace).glob("*.json")
        if path.name not in ("01_raw.json", "02_clean.json")
    ]
    assert len(structured) >= 5
    outputs = [path.read_text() for path in structured]
    outputs.append((workspace["data"] / "review" / "ch02.md").read_text())
    for output in outputs:
        assert "Further Reading" not in output
        assert "Gardener 1999" not in output


def test_the_checklist_is_one_item_with_all_its_entries(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    # Entries run across the page break and over wrapped lines; the text
    # before the first bullet and the table's caption are not entries.
    assert read_step_file(workspace, "05_checklist.json") == [
        {
            "id": "checklist:ch02",
            "section_id": "section:2.3",
            "entries": [
                "A hedge keeps the goats out and is drawn as a green line.",
                "A pond holds the rain.",
            ],
        }
    ]


def test_every_discussion_question_is_its_own_item(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    # "2010. Count them twice." starts like a question, but 3 comes after 2:
    # it is the wrapped end of question 2.
    assert read_step_file(workspace, "05_questions.json") == [
        {
            "id": "question:ch02:1",
            "number": 1,
            "section_id": "section:2.4",
            "text": "Why would a garden need a hedge if it has no goats?",
        },
        {
            "id": "question:ch02:2",
            "number": 2,
            "section_id": "section:2.4",
            "text": "How many bushes were planted in 2010. Count them twice.",
        },
        {
            "id": "question:ch02:3",
            "number": 3,
            "section_id": "section:2.4",
            "text": "Draw the garden from above.",
        },
    ]


def test_review_page_shows_the_checklist_and_the_questions(workspace, run_ingest):
    run_ingest("ch02")

    lines = (workspace["data"] / "review" / "ch02.md").read_text().splitlines()
    assert "- Checklist entries: 2" in lines
    assert "- Discussion questions: 3" in lines
    checklist = lines.index("## Checklist")
    assert lines[checklist + 2 : checklist + 6] == [
        "checklist:ch02 (in 2.3) · pending",
        "",
        "- A hedge keeps the goats out and is drawn as a green line.",
        "- A pond holds the rain.",
    ]
    questions = lines.index("## Discussion questions")
    assert lines[questions + 2 : questions + 5] == [
        "- question:ch02:1 (in 2.4) · pending: Why would a garden need a hedge if it has no goats?",
        "- question:ch02:2 (in 2.4) · pending: How many bushes were planted in 2010. Count them twice.",
        "- question:ch02:3 (in 2.4) · pending: Draw the garden from above.",
    ]
