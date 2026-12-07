"""Tests for the `ingest` command. They check only the files the command writes."""

import json

from conftest import FOOTER, HEADER


def test_raw_step_holds_every_page_unchanged(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    raw = json.loads((workspace["data"] / "ingest" / "ch02" / "01_raw.json").read_text())
    assert [page["page"] for page in raw] == [1, 2, 3]
    assert HEADER in raw[0]["text"]
    assert FOOTER.format(page=2) in raw[1]["text"]
    assert "flower-\npot" in raw[0]["text"]


def test_clean_step_drops_browser_lines_and_joins_split_words(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    clean = json.loads((workspace["data"] / "ingest" / "ch02" / "02_clean.json").read_text())
    assert [page["page"] for page in clean] == [1, 2, 3]
    text = "\n".join(page["text"] for page in clean)
    assert "10:55 AM" not in text
    assert "https://" not in text
    assert "waters every flowerpot before breakfast." in text
    assert "a well-known garden." in text
    assert "has a sub-system of pipes" in text


def test_from_step_reuses_the_outputs_of_earlier_steps(workspace, run_ingest):
    run_ingest("ch02")
    raw_file = workspace["data"] / "ingest" / "ch02" / "01_raw.json"
    edited = [{"page": 1, "text": "A hand-edited page about a scare-\ncrow."}]
    raw_file.write_text(json.dumps(edited))

    result = run_ingest("ch02", "--from-step", "2")

    assert result.returncode == 0, result.stderr
    assert json.loads(raw_file.read_text()) == edited
    clean = json.loads((workspace["data"] / "ingest" / "ch02" / "02_clean.json").read_text())
    assert clean == [{"page": 1, "text": "A hand-edited page about a scarecrow."}]


def test_clean_step_keeps_real_hyphens_in_split_words(workspace, run_ingest):
    run_ingest("ch02")

    clean = json.loads((workspace["data"] / "ingest" / "ch02" / "02_clean.json").read_text())
    text = "\n".join(page["text"] for page in clean)
    # "Hand-made" is written on one line elsewhere, capitalised.
    assert "Every hand-made tool is old." in text
    # The part after the break starts with a capital letter.
    assert "leads to the Potting-Shed door." in text


def test_unknown_chapter_gives_a_clear_error(run_ingest):
    result = run_ingest("ch99")

    assert result.returncode != 0
    assert "Unknown chapter 'ch99'" in result.stderr
    assert "Traceback" not in result.stderr


def test_from_step_must_be_an_existing_step(run_ingest):
    result = run_ingest("ch02", "--from-step", "6")

    assert result.returncode != 0
    assert "invalid choice" in result.stderr
