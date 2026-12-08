"""Tests for concepts that more than one chapter defines, through the
`ingest` and `review` commands.

In the fixtures, Chapter 2 defines "hedge" ("A row of bushes.") and
Chapter 1's "hedgerow" takes that name, so both chapters have concept:hedge.
"""

import json


def review_page(workspace, chapter: str) -> list[str]:
    return (workspace["data"] / "review" / f"{chapter}.md").read_text().splitlines()


def test_a_concept_another_chapter_approved_shows_that_chapters_definition(
    workspace, run_ingest, run_review
):
    run_ingest("ch02")
    run_review("ch02", "approve", "concept:hedge")

    result = run_ingest("ch01")

    assert result.returncode == 0, result.stderr
    lines = review_page(workspace, "ch01")
    # Next to this chapter's definition, so I can tell whether the two
    # chapters mean the same thing.
    hedge = lines.index("### concept:hedge · pending")
    assert "Also defined in ch02: A row of bushes." in lines[hedge : hedge + 12]
    # And listed first, as something to decide.
    look = lines[lines.index("## Needs a look") : lines.index("## Counts")]
    assert "- concept:hedge · pending: also defined in ch02" in look


def test_only_approved_concepts_of_other_chapters_are_shown(workspace, run_ingest):
    # Chapter 2's hedge has no verdict: it may never reach the knowledge
    # base, so there is nothing to compare with yet.
    run_ingest("ch02")

    run_ingest("ch01")

    page = "\n".join(review_page(workspace, "ch01"))
    assert "also defined in" not in page.lower()


def test_correcting_a_concepts_name_gives_it_the_id_of_that_name(
    workspace, run_ingest, run_review
):
    # Chapter 1's concept means something else: I give it a name of its own,
    # so it does not share Chapter 2's id in the knowledge base.
    run_ingest("ch02")
    run_review("ch02", "approve", "concept:hedge")
    run_ingest("ch01")

    result = run_review("ch01", "correct", "concept:hedge", "name", "field hedge")

    assert result.returncode == 0, result.stderr
    approved = json.loads((workspace["review"] / "ch01.approved.json").read_text())
    [concept] = approved["concepts"]
    assert concept["id"] == "concept:field-hedge"
    assert concept["name"] == "field hedge"
    # Judged now, so no longer something to decide.
    look = review_page(workspace, "ch01")
    look = look[look.index("## Needs a look") : look.index("## Counts")]
    assert "- concept:hedge · pending: also defined in ch02" not in look


def test_a_concept_named_like_another_chapters_synonym_is_flagged(
    workspace, run_ingest, run_review
):
    # Chapter 2's "bed" has the synonym "garden bed". Chapter 1 defines
    # "garden bed": it keeps its own id, but it may be the same concept under
    # another name, so I am asked to decide.
    run_ingest("ch02")
    run_review("ch02", "approve", "concept:bed")
    script = json.loads(workspace["script"].read_text())
    script["concepts:ch01"]["output"]["concepts"].append(
        {
            "name": "garden bed",
            "synonyms": [],
            "definition": {
                "text": "Where the gardener sleeps.",
                "quote": "A garden bed is where the gardener sleeps.",
                "section_id": "section:1.2",
            },
            "sections": ["section:1.2"],
        }
    )
    workspace["script"].write_text(json.dumps(script))

    result = run_ingest("ch01")

    assert result.returncode == 0, result.stderr
    lines = review_page(workspace, "ch01")
    look = lines[lines.index("## Needs a look") : lines.index("## Counts")]
    assert "- concept:garden-bed · pending: failed quote check, might be concept:bed in ch02" in look
    bed = lines.index("### concept:garden-bed · pending")
    note = (
        "Might be concept:bed in ch02, which has the synonym “garden bed”:"
        " Soil kept for planting."
    )
    assert note in lines[bed : bed + 14]
