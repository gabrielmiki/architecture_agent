"""Tests for concepts, through the `ingest` command.

The model is the scripted responder (see conftest), so these run offline.
"""

import json

from conftest import CH02_CONCEPTS


def read_step_file(workspace, chapter: str, name: str):
    return json.loads((workspace["data"] / "ingest" / chapter / name).read_text())


def test_concepts_come_only_from_terms_the_chapter_defines(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    concepts = read_step_file(workspace, "ch02", "07_concepts.json")
    names = [concept["name"] for concept in concepts]
    # "wall" was proposed with a quote that does not name it.
    assert "wall" not in names
    assert "concept:wall" not in [concept["id"] for concept in concepts]
    [dropped] = read_step_file(workspace, "ch02", "07_dropped_concepts.json")
    assert dropped == CH02_CONCEPTS["concepts"][-1]
    bed = next(concept for concept in concepts if concept["name"] == "bed")
    assert bed == {
        "id": "concept:bed",
        "name": "bed",
        "synonyms": ["garden bed"],
        "definition": {
            "text": "Soil kept for planting.",
            "quote": "A bed is a patch of soil set apart for planting.",
            "section_id": "section:2.5.2",
        },
        "sections": ["section:2.5.2"],
    }


def test_every_defining_quote_is_checked(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    concepts = read_step_file(workspace, "ch02", "08_checked_concepts.json")
    checks = {concept["id"]: concept["definition"]["check"] for concept in concepts}
    # The pond's quote is invented: it is kept, marked failed.
    assert checks["concept:pond"] == "failed"
    assert checks["concept:bed"] == "passed"
    assert checks["concept:hedge"] == "passed"


def test_concepts_with_a_shared_name_are_merged_under_one_canonical_name(
    workspace, run_ingest
):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    concepts = read_step_file(workspace, "ch02", "07_concepts.json")
    assert [concept["id"] for concept in concepts] == [
        "concept:hedge",
        "concept:bed",
        "concept:pond",
    ]
    # "hedgerow" listed "hedge" as a synonym: it is the same concept. The
    # first proposal names it and keeps its definition; the other's name
    # becomes a synonym and its sections are added.
    hedge = concepts[0]
    assert hedge["name"] == "hedge"
    assert hedge["synonyms"] == ["hedgerow"]
    assert hedge["definition"]["text"] == "A row of bushes."
    assert hedge["sections"] == ["section:2.1.1", "section:2.1.3", "section:2.1.5"]


def test_a_concept_already_named_in_another_chapter_takes_that_name(
    workspace, run_ingest
):
    run_ingest("ch02")

    result = run_ingest("ch01")

    assert result.returncode == 0, result.stderr
    concepts = read_step_file(workspace, "ch01", "08_checked_concepts.json")
    assert [concept["id"] for concept in concepts] == ["concept:hedge", "concept:lawn"]
    # Chapter 1 calls its "hedgerow" "hedge" too, the name Chapter 2 gave
    # it: it is the same concept. It keeps its own definition, quote and
    # sections, which are in this chapter.
    hedge = concepts[0]
    assert hedge["name"] == "hedge"
    assert hedge["synonyms"] == ["hedgerow", "hedgerows"]
    assert hedge["definition"] == {
        "text": "A hedge by a field.",
        "quote": "A hedgerow is a hedge along the edge of a field.",
        "section_id": "section:1.1",
        "check": "passed",
    }
    assert hedge["sections"] == ["section:1.1"]


def test_without_other_chapters_a_concept_keeps_its_own_name(workspace, run_ingest):
    result = run_ingest("ch01")

    assert result.returncode == 0, result.stderr
    concepts = read_step_file(workspace, "ch01", "07_concepts.json")
    assert [concept["id"] for concept in concepts] == ["concept:hedgerow", "concept:lawn"]


def test_review_page_shows_concepts_with_their_quotes_and_sections(workspace, run_ingest):
    run_ingest("ch02")

    lines = (workspace["data"] / "review" / "ch02.md").read_text().splitlines()
    assert "- Concepts: 3 (1 failed quote check, 1 dropped)" in lines
    concepts = lines[lines.index("## Concepts") :]
    hedge = concepts.index("### concept:hedge · pending")
    assert concepts[hedge : hedge + 9] == [
        "### concept:hedge · pending",
        "",
        "Synonyms: hedgerow",
        "",
        "**Definition**: A row of bushes.",
        "",
        "> A hedge is a row of bushes. (2.1.1)",
        "",
        "Sections: 2.1.1, 2.1.3, 2.1.5",
    ]
    pond = concepts.index("### concept:pond · pending")
    assert concepts[pond + 2] == "Synonyms: none"
    assert concepts[pond + 8] == "**⚠ Quote not found in 2.2.**"
    dropped = lines[lines.index("## Concepts dropped") :]
    assert '- wall: "A hedge keeps the goats out." (2.1.3)' in dropped


def test_a_known_name_wins_over_the_chapters_own_first_name(workspace, run_ingest):
    # Chapter 1 first: it names the concept "hedgerow". Chapter 2 proposes
    # "hedge" first and "hedgerow" second; the two are one concept, and it
    # must keep the name Chapter 1 gave it, or it would have two ids.
    run_ingest("ch01")

    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    concepts = read_step_file(workspace, "ch02", "07_concepts.json")
    assert [concept["id"] for concept in concepts] == [
        "concept:hedgerow",
        "concept:bed",
        "concept:pond",
    ]
    # Its synonyms are Chapter 2's own names for it, not Chapter 1's.
    hedgerow = concepts[0]
    assert hedgerow["synonyms"] == ["hedge"]
    assert hedgerow["definition"]["quote"] == "A hedge is a row of bushes."


def test_another_chapters_synonym_does_not_give_a_concept_its_name(
    workspace, run_ingest
):
    # Chapter 2's "bed" has the synonym "garden bed". Chapter 1 defines
    # "garden bed" in a sense of its own; another chapter's synonym may mean
    # something else, so the concept keeps its own name and its own id.
    run_ingest("ch02")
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
    concepts = read_step_file(workspace, "ch01", "07_concepts.json")
    assert [concept["id"] for concept in concepts] == [
        "concept:hedge",
        "concept:lawn",
        "concept:garden-bed",
    ]
    assert concepts[2]["synonyms"] == []
