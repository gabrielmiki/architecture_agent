"""Tests for the passages step, through the `ingest` command."""

import json


def read_step_file(workspace, name: str):
    return json.loads((workspace["data"] / "ingest" / "ch02" / name).read_text())


def read_passages(workspace) -> list[dict]:
    return read_step_file(workspace, "06_passages.json")


def test_a_long_section_is_split_into_passages_at_sentence_boundaries(
    workspace, run_ingest
):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    hedge_uses = [p for p in read_passages(workspace) if p["section_id"] == "section:2.1.3"]
    # The heading path takes 13 of the 90 words. The next sentence ("Nobody
    # has ...", 15 words) would bring the first passage to 94, so it starts
    # the second. Sentences that wrap across lines are joined; each bullet
    # starts a sentence of its own, even without a full stop.
    assert hedge_uses == [
        {
            "id": "passage:2.1.3:1",
            "section_id": "section:2.1.3",
            "text": "A Made-Up Chapter > Hedge Style > What the Hedge Style Is For\n"
            "A hedge keeps the goats out. The gardener lists its other uses: "
            "• It shades the bench • It fences in the hens. "
            "It also keeps the wind off the young beans in the vegetable beds "
            "behind it. Birds build their nests deep inside it, where the cats "
            "cannot reach them. In winter the bare branches still slow the snow "
            "as it drifts across the lawn.",
        },
        {
            "id": "passage:2.1.3:2",
            "section_id": "section:2.1.3",
            "text": "A Made-Up Chapter > Hedge Style > What the Hedge Style Is For\n"
            "Nobody has ever counted how many bushes it holds, and nobody wants "
            "to start now. Its roots hold the bank of the ditch together when "
            "the autumn rain comes.",
        },
    ]
    for passage in hedge_uses:
        assert len(passage["text"].split()) <= 90


def test_a_sentence_longer_than_the_limit_is_kept_whole_in_its_own_passage(
    workspace, run_ingest
):
    run_ingest("ch02")

    elements = [p for p in read_passages(workspace) if p["section_id"] == "section:2.1.2"]
    heading = "A Made-Up Chapter > Hedge Style > Elements, Relations, and Properties\n"
    assert [p["id"] for p in elements] == ["passage:2.1.2:1", "passage:2.1.2:2"]
    assert elements[0]["text"] == heading + "Its elements are bushes, planted in a row."
    # The 104-word sentence is not cut: a passage ends only where a sentence does.
    assert elements[1]["text"].startswith(heading + "Each bush has a height,")
    assert elements[1]["text"].endswith("a new one is planted in its place.")
    assert len(elements[1]["text"].split()) == 104 + 11


def test_passages_come_only_from_body_sections_and_never_hold_a_caption(
    workspace, run_ingest
):
    run_ingest("ch02")

    passages = read_passages(workspace)
    sections = {s["id"]: s for s in read_step_file(workspace, "04_sections.json")}
    # Sections with text of their own, in book order. 2.1 has only
    # subsections; the checklist (2.3) and the discussion questions (2.4)
    # are items of their own, so a question never retrieves itself.
    assert list(dict.fromkeys(p["section_id"] for p in passages)) == [
        "section:2",
        "section:2.1.1",
        "section:2.1.2",
        "section:2.1.3",
        "section:2.1.4",
        "section:2.1.5",
        "section:2.1.6",
        "section:2.2",
        "section:2.5.1",
        "section:2.5.2",
        "section:2.5.3",
        "section:2.5.4",
        "section:2.5.5",
    ]
    for passage in passages:
        heading, body = passage["text"].split("\n", 1)
        section = sections[passage["section_id"]]
        assert heading.endswith(section["title"])
        assert body in " ".join(section["text"].split())
    for figure in read_step_file(workspace, "04_figures.json"):
        for passage in passages:
            assert figure["caption"] not in passage["text"], figure["id"]


def test_review_page_summarises_the_passages(workspace, run_ingest):
    run_ingest("ch02")

    lines = (workspace["data"] / "review" / "ch02.md").read_text().splitlines()
    assert "- Passages: 15 (1 over 90 words)" in lines
    summary = lines.index("## Passages")
    # Sizes count the heading path: 2.1.3's passages are 13 + 66 and 13 + 29.
    assert "- 2.1.3: 2 passages, 42-79 words" in lines[summary:]
    assert "- 2.1.1: 1 passage, 15 words" in lines[summary:]
    over = lines.index("## Passages over 90 words")
    assert lines[over + 4] == "- passage:2.1.2:2 (115 words)"
