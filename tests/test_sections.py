"""Tests for the sections step and the review page, through the `ingest` command."""

import json


def read_sections(workspace) -> list[dict]:
    path = workspace["data"] / "ingest" / "ch02" / "03_sections.json"
    return json.loads(path.read_text())


def test_sections_follow_the_fixture_numbering(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    tree = [
        (section["id"], section["title"], section["parent_id"])
        for section in read_sections(workspace)
    ]
    assert tree == [
        ("section:2", "A Made-Up Chapter", None),
        ("section:2.1", "Hedge Style", "section:2"),
        ("section:2.1.1", "Overview", "section:2.1"),
        ("section:2.1.2", "Elements, Relations, and Properties", "section:2.1"),
        ("section:2.1.3", "What the Hedge Style Is For", "section:2.1"),
        ("section:2.1.4", "Notations for the Hedge Style", "section:2.1"),
        ("section:2.1.5", "Relation to Other Styles", "section:2.1"),
        ("section:2.1.6", "Examples Using the Hedge Style", "section:2.1"),
        ("section:2.2", "Pond Style", "section:2"),
        ("section:2.3", "Summary Checklist", "section:2"),
        ("section:2.4", "Discussion Questions", "section:2"),
        ("section:2.5", "Garden Views", "section:2"),
        ("section:2.5.1", "Overview", "section:2.5"),
        ("section:2.5.2", "Elements, Relations, and Properties of Garden Views", "section:2.5"),
        ("section:2.5.3", "What Garden Views Are For", "section:2.5"),
        ("section:2.5.4", "Notations for Garden Views", "section:2.5"),
        ("section:2.5.5", "Relation to Other Views", "section:2.5"),
        # 2.6 For Further Reading is dropped.
    ]
    for section in read_sections(workspace):
        assert section["id"] == f"section:{section['number']}"


def test_introduction_is_kept_and_no_section_is_empty(workspace, run_ingest):
    run_ingest("ch02")

    sections = read_sections(workspace)
    introduction = sections[0]
    assert introduction["text"].startswith("This invented chapter talks about")
    assert introduction["text"].endswith("Hand-made tools hang on the wall.")
    # A section with no text of its own must at least have subsections.
    parents = {section["parent_id"] for section in sections}
    for section in sections:
        assert section["text"] or section["id"] in parents, section["id"]


def test_section_text_runs_across_pages_and_keeps_lookalike_lines(workspace, run_ingest):
    run_ingest("ch02")

    by_id = {section["id"]: section for section in read_sections(workspace)}
    pond = by_id["section:2.2"]["text"]
    assert pond.startswith("A pond holds the rain.")  # page 1
    assert "leads to the Potting-Shed door." in pond  # page 2
    assert "Figure\n2.2 shows the hedge from above." in by_id["section:2.1.4"]["text"]
    assert by_id["section:2.1.6"]["text"].endswith("2. Water the roots in summer.")


def test_review_page_shows_the_section_tree_and_counts(workspace, run_ingest):
    run_ingest("ch02")

    page = (workspace["data"] / "review" / "ch02.md").read_text()
    lines = page.splitlines()
    assert "- Sections: 17" in lines
    assert "- 2 A Made-Up Chapter (21 words)" in lines
    assert "  - 2.1 Hedge Style (0 words)" in lines
    assert "    - 2.1.1 Overview (7 words)" in lines
    assert "  - 2.3 Summary Checklist (27 words)" in lines
    # Lines that look like headings but broke the numbering are listed,
    # so a heading lost by extraction does not vanish into the text.
    assert "- in 2.2: `2.1 Hedge Style for its roots.`" in lines


def test_from_step_3_rebuilds_sections_from_the_clean_step(workspace, run_ingest):
    run_ingest("ch02")
    clean_file = workspace["data"] / "ingest" / "ch02" / "02_clean.json"
    edited = [{"page": 1, "text": "2. Edited\nIntro.\n2.1 Only Section\nBody."}]
    clean_file.write_text(json.dumps(edited))

    result = run_ingest("ch02", "--from-step", "3")

    assert result.returncode == 0, result.stderr
    assert json.loads(clean_file.read_text()) == edited
    assert [s["title"] for s in read_sections(workspace)] == ["Edited", "Only Section"]
    page = (workspace["data"] / "review" / "ch02.md").read_text()
    assert "- Sections: 2" in page.splitlines()
