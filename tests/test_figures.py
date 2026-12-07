"""Tests for the figures step, through the `ingest` command."""

import json

from PIL import Image


def read_step_file(workspace, name: str):
    return json.loads((workspace["data"] / "ingest" / "ch02" / name).read_text())


def test_figures_have_captions_home_sections_and_mentions(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    assert read_step_file(workspace, "04_figures.json") == [
        {
            "id": "fig:2.1",
            "number": "2.1",
            "caption": "A hedge seen from the side, with all of its bushes in one row",
            "image": "images/fig_2.1.png",
            "section_id": "section:2.1.1",
            "mentioned_in": ["section:2.2"],
        },
        {
            "id": "fig:2.2",
            "number": "2.2",
            "caption": "The pond after a storm",
            "image": "images/fig_2.2.png",
            "section_id": "section:2.2",
            "mentioned_in": ["section:2.1.4", "section:2.2"],
        },
        {
            # The next caption comes first: no picture, first line only,
            # and without the word broken at its end.
            "id": "fig:2.3",
            "number": "2.3",
            "caption": "A path that has lost its",
            "image": None,
            "section_id": "section:2.2",
            "mentioned_in": [],
        },
        {
            "id": "fig:2.4",
            "number": "2.4",
            "caption": "A wall of stones",
            "image": "images/fig_2.4.png",
            "section_id": "section:2.2",
            # "Figure 2.4 and 2.1.3": 2.1.3 is a section, not figure 2.1.
            "mentioned_in": ["section:2.1.5"],
        },
        {
            # Its picture is missing: the uncaptioned picture after the
            # next heading must not be given to it.
            "id": "fig:2.5",
            "number": "2.5",
            "caption": "A gate with no picture",
            "image": None,
            "section_id": "section:2.2",
            "mentioned_in": [],
        },
        {
            "id": "table:2.1",
            "number": "2.1",
            "caption": "The garden in short",
            "image": "images/table_2.1.png",
            "section_id": "section:2.3",
            "mentioned_in": [],
        },
    ]


def test_each_picture_is_saved_once_and_the_margin_icon_is_not(workspace, run_ingest):
    run_ingest("ch02")

    images = workspace["data"] / "ingest" / "ch02" / "images"
    saved = {path.name: Image.open(path) for path in images.iterdir()}
    # The fixture's pictures are plain colours, so size and colour say
    # which picture was saved under which name.
    assert {name: (image.size, image.getpixel((0, 0))) for name, image in saved.items()} == {
        "fig_2.1.png": ((120, 80), (255, 0, 0)),  # red
        "fig_2.2.png": ((120, 80), (0, 0, 255)),  # blue, on the next page
        "fig_2.4.png": ((120, 80), (128, 0, 128)),  # purple
        "table_2.1.png": ((100, 60), (255, 255, 0)),  # yellow
    }


def test_review_page_flags_unmatched_figures_and_shows_each_picture(workspace, run_ingest):
    run_ingest("ch02")

    page = (workspace["data"] / "review" / "ch02.md").read_text()
    lines = page.splitlines()
    assert "- Figures: 6 (2 unmatched)" in lines
    # Unmatched figures come first, so they are not missed.
    assert page.index("## Unmatched figures") < page.index("## Figures")
    assert "- fig:2.3 in 2.2: A path that has lost its" in lines
    assert "- fig:2.5 in 2.2: A gate with no picture" in lines
    # Each figure: its picture (the link is relative to the review page),
    # its caption, its home section and where it is mentioned.
    assert "### fig:2.2 (in 2.2) · pending" in lines
    assert "![fig:2.2](../ingest/ch02/images/fig_2.2.png)" in lines
    assert "The pond after a storm" in lines
    assert "Mentioned in: 2.1.4, 2.2" in lines
    assert "### fig:2.3 (in 2.2) · pending" in lines
    assert "No picture found." in lines


def test_captions_are_cut_out_of_the_section_text(workspace, run_ingest):
    run_ingest("ch02")

    before = {s["id"]: s["text"] for s in read_step_file(workspace, "03_sections.json")}
    after = {s["id"]: s["text"] for s in read_step_file(workspace, "04_sections.json")}
    assert "Figure 2.1 A hedge seen" in " ".join(before["section:2.1.1"].split())
    assert after["section:2.1.1"] == "A hedge is a row of bushes."
    assert "Figure 2.2" not in after["section:2.2"]
    # An unmatched caption loses only its first line; the rest stays as
    # text, starting with the whole word that was broken at the line end.
    assert after["section:2.2"].endswith("the gate.\npicture, near the gate")
    assert after["section:2.3"].startswith("Nothing here comes from a real book.\n\u2022")


def test_rerunning_the_figures_step_starts_from_an_empty_images_folder(
    workspace, run_ingest
):
    run_ingest("ch02")
    images = workspace["data"] / "ingest" / "ch02" / "images"
    (images / "fig_9.9.png").write_bytes(b"left from an older run")

    result = run_ingest("ch02", "--from-step", "4")

    assert result.returncode == 0, result.stderr
    assert sorted(path.name for path in images.iterdir()) == [
        "fig_2.1.png",
        "fig_2.2.png",
        "fig_2.4.png",
        "table_2.1.png",
    ]


def test_a_caption_missing_from_the_section_text_is_listed_for_review(
    workspace, run_ingest
):
    run_ingest("ch02")
    sections_file = workspace["data"] / "ingest" / "ch02" / "03_sections.json"
    sections = json.loads(sections_file.read_text())
    for section in sections:
        if section["id"] == "section:2.1.1":
            section["text"] = "A hedge is a row of bushes."  # caption edited out
    sections_file.write_text(json.dumps(sections))

    result = run_ingest("ch02", "--from-step", "4")

    assert result.returncode == 0, result.stderr
    figures = {f["id"]: f for f in read_step_file(workspace, "04_figures.json")}
    assert figures["fig:2.1"]["section_id"] is None
    page = (workspace["data"] / "review" / "ch02.md").read_text()
    missing = page.split("## Captions not found in the section text")[1].split("##")[0]
    assert "- fig:2.1: A hedge seen from the side, with all of its bushes in one row" in missing
