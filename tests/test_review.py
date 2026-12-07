"""Tests for the review gate, through the `ingest` and `review` commands.

The owner records verdicts with `review`; `ingest` only reads them.
"""

import json

import yaml


def review_page(workspace, chapter: str = "ch02") -> str:
    return (workspace["data"] / "review" / f"{chapter}.md").read_text()


def test_items_without_a_verdict_are_pending(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    page = review_page(workspace)
    assert "### style:2.1 Hedge Style (viewtype:module) · pending" in page
    assert "### concept:bed · pending" in page
    assert "### fig:2.1 (in 2.1.1) · pending" in page
    assert "checklist:ch02 (in 2.3) · pending" in page
    assert "- question:ch02:1 (in 2.4) · pending: " in page
    # The page ends with the chapter's summary: 15 items, none reviewed.
    summary = page[page.index("## Review summary") :]
    assert "- Approved: 0 (0 corrected)" in summary
    assert "- Pending: 15" in summary
    assert "- Changed since the verdict: 0" in summary
    assert "- Rejected: 0" in summary
    # Ingest never writes the review file.
    assert not (workspace["review"] / "ch02.yaml").exists()


def test_a_verdict_survives_a_rerun(workspace, run_ingest, run_review):
    run_ingest("ch02")

    result = run_review("ch02", "approve", "style:2.1", "concept:bed")

    assert result.returncode == 0, result.stderr
    review_file = workspace["review"] / "ch02.yaml"
    verdicts = yaml.safe_load(review_file.read_text())
    assert verdicts["style:2.1"]["verdict"] == "approved"
    assert verdicts["concept:bed"]["verdict"] == "approved"
    assert "### style:2.1 Hedge Style (viewtype:module) · approved" in review_page(workspace)

    before = review_file.read_text()
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    assert review_file.read_text() == before
    page = review_page(workspace)
    assert "### style:2.1 Hedge Style (viewtype:module) · approved" in page
    assert "### concept:bed · approved" in page
    assert "- Approved: 2 (0 corrected)" in page
    assert "- Pending: 13" in page


def test_changing_an_approved_item_flags_it_as_changed(workspace, run_ingest, run_review):
    run_ingest("ch02")
    run_review("ch02", "approve", "style:2.1", "concept:bed")
    # A prompt change makes the model write a different card.
    cards_file = workspace["data"] / "ingest" / "ch02" / "07_cards.json"
    cards = json.loads(cards_file.read_text())
    cards[0]["fields"]["purpose"]["text"] = "Keeping sheep out."
    cards_file.write_text(json.dumps(cards))

    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    page = review_page(workspace)
    assert "### style:2.1 Hedge Style (viewtype:module) · changed" in page
    assert "### concept:bed · approved" in page
    assert "- Approved: 1 (0 corrected)" in page
    assert "- Changed since the verdict: 1" in page

    # Approving it again accepts the new content.
    result = run_review("ch02", "approve", "style:2.1")

    assert result.returncode == 0, result.stderr
    assert "### style:2.1 Hedge Style (viewtype:module) · approved" in review_page(workspace)


def approved_output(workspace, chapter: str = "ch02") -> dict:
    return json.loads((workspace["data"] / "approved" / f"{chapter}.json").read_text())


def ids(items: list[dict]) -> list[str]:
    return [item["id"] for item in items]


def test_only_approved_items_are_approved_output(workspace, run_ingest, run_review):
    run_ingest("ch02")
    run_review("ch02", "approve", "viewtype:module", "concept:bed", "fig:2.1", "question:ch02:2")
    run_review("ch02", "reject", "concept:pond")
    run_review("ch02", "approve", "concept:hedge")
    # concept:hedge changes after its approval.
    concepts_file = workspace["data"] / "ingest" / "ch02" / "07_concepts.json"
    concepts = json.loads(concepts_file.read_text())
    concepts[0]["definition"]["text"] = "A line of bushes."
    concepts_file.write_text(json.dumps(concepts))

    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    approved = approved_output(workspace)
    assert ids(approved["viewtype_cards"]) == ["viewtype:module"]
    assert ids(approved["style_cards"]) == []  # pending
    assert ids(approved["concepts"]) == ["concept:bed"]  # not pond, not hedge
    assert ids(approved["figures"]) == ["fig:2.1"]
    assert ids(approved["checklists"]) == []
    assert ids(approved["questions"]) == ["question:ch02:2"]
    bed = approved["concepts"][0]
    assert bed["definition"]["text"] == "Soil kept for planting."

    # The cards and concepts, paraphrased with short quotes, are committed
    # beside the review file. Figures, the checklist and the questions are
    # the book's own text, so they stay in data/.
    committed = json.loads((workspace["review"] / "ch02.approved.json").read_text())
    assert committed == {
        "viewtype_cards": approved["viewtype_cards"],
        "style_cards": [],
        "concepts": approved["concepts"],
    }


def test_a_correction_replaces_the_extracted_field(workspace, run_ingest, run_review):
    run_ingest("ch02")

    result = run_review(
        "ch02", "correct", "concept:bed", "definition.text", "Soil set apart for planting."
    )

    assert result.returncode == 0, result.stderr
    verdicts = yaml.safe_load((workspace["review"] / "ch02.yaml").read_text())
    assert verdicts["concept:bed"]["verdict"] == "corrected"
    assert verdicts["concept:bed"]["corrections"] == {
        "definition.text": "Soil set apart for planting."
    }
    [bed] = approved_output(workspace)["concepts"]
    assert bed["definition"]["text"] == "Soil set apart for planting."
    assert bed["definition"]["quote"] == "A bed is a patch of soil set apart for planting."
    page = review_page(workspace)
    assert "### concept:bed · corrected" in page
    assert "- concept:bed, definition.text: Soil set apart for planting." in page
    assert "- Approved: 1 (1 corrected)" in page

    # A re-run keeps the correction, and the step file keeps the model's words.
    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    [bed] = approved_output(workspace)["concepts"]
    assert bed["definition"]["text"] == "Soil set apart for planting."
    checked = json.loads(
        (workspace["data"] / "ingest" / "ch02" / "08_checked_concepts.json").read_text()
    )
    assert checked[1]["definition"]["text"] == "Soil kept for planting."


def test_a_correction_must_name_a_field_of_the_item(workspace, run_ingest, run_review):
    run_ingest("ch02")

    result = run_review("ch02", "correct", "concept:bed", "definition.txt", "Soil.")

    assert result.returncode != 0
    assert "concept:bed has no field 'definition.txt'" in result.stderr
    assert "Traceback" not in result.stderr
    assert not (workspace["review"] / "ch02.yaml").exists()


def test_doubtful_items_come_first(workspace, run_ingest, run_review):
    run_ingest("ch02")
    run_review("ch02", "approve", "concept:hedge", "fig:2.5")
    concepts_file = workspace["data"] / "ingest" / "ch02" / "07_concepts.json"
    concepts = json.loads(concepts_file.read_text())
    concepts[0]["definition"]["text"] = "A line of bushes."
    concepts_file.write_text(json.dumps(concepts))

    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    page = review_page(workspace)
    doubtful = page[page.index("## Needs a look") : page.index("## Counts")]
    assert doubtful.splitlines()[2:] == [
        "- concept:hedge · changed: changed since the verdict",
        "- style:2.1 · pending: failed quote check",
        "- concept:pond · pending: failed quote check",
        "- fig:2.3 · pending: no picture",
        "",
    ]
    # fig:2.5 has no picture either, but the owner already approved it.


def test_an_unknown_id_records_nothing(workspace, run_ingest, run_review):
    run_ingest("ch02")

    result = run_review("ch02", "approve", "concept:bed", "concept:moat")

    assert result.returncode != 0
    assert "no item 'concept:moat'" in result.stderr
    assert "Traceback" not in result.stderr
    # concept:bed came first but is not recorded either: all or nothing.
    assert not (workspace["review"] / "ch02.yaml").exists()


def test_a_verdict_must_be_approved_rejected_or_corrected(workspace, run_ingest):
    workspace["review"].mkdir()
    (workspace["review"] / "ch02.yaml").write_text(
        "concept:bed:\n  verdict: fine\n  hash: abc\n"
    )

    result = run_ingest("ch02")

    assert result.returncode != 0
    assert "concept:bed has verdict 'fine'" in result.stderr
    assert "Traceback" not in result.stderr


def test_approving_refuses_corrections_the_item_no_longer_fits(
    workspace, run_ingest, run_review
):
    run_ingest("ch02")
    run_review("ch02", "correct", "checklist:ch02", "entries.1", "A pond keeps the rain.")
    # The checklist loses its second entry: the correction has nothing to replace.
    checklist_file = workspace["data"] / "ingest" / "ch02" / "05_checklist.json"
    checklists = json.loads(checklist_file.read_text())
    del checklists[0]["entries"][1]
    checklist_file.write_text(json.dumps(checklists))
    run_ingest("ch02", "--from-step", "6")
    before = (workspace["review"] / "ch02.yaml").read_text()

    result = run_review("ch02", "approve", "checklist:ch02")

    assert result.returncode != 0
    assert "checklist:ch02 has no field 'entries.1'" in result.stderr
    assert "Traceback" not in result.stderr
    assert (workspace["review"] / "ch02.yaml").read_text() == before
    # The chapter still builds: the item is simply changed.
    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    assert "- checklist:ch02 · changed: changed since the verdict" in review_page(workspace)


def test_a_verdict_must_be_written_as_a_mapping(workspace, run_ingest):
    workspace["review"].mkdir()
    (workspace["review"] / "ch02.yaml").write_text("concept:bed: approved\n")

    result = run_ingest("ch02")

    assert result.returncode != 0
    assert "concept:bed needs a verdict and a hash below it" in result.stderr
    assert "Traceback" not in result.stderr
