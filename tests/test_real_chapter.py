"""Local-only checks: ingest the real Chapters 1 and 2.

Runs only where the books exist (the owner's machine) and is skipped elsewhere.
It asserts structure, never book text, so nothing from the book enters git.
Run with `-s` to see how many line-end hyphens were resolved.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from architecture_agent.config import sources_path
from architecture_agent.style_cards import CARD_FIELDS
from architecture_agent.viewtype_cards import VIEWTYPE_FIELDS
from conftest import without_credentials

pytestmark = pytest.mark.skipif(
    not sources_path().exists(), reason="the book sources are not on this machine"
)


# The same made-up reply for every style. It cites no real section, so every
# quote check fails: this test checks which styles are found, not the cards.
ANY_STYLE = {
    "output": {
        name: {"text": "Made up.", "quote": "Made up.", "section_id": "section:0"}
        for name in CARD_FIELDS
    },
    "input_tokens": 0,
    "output_tokens": 0,
}


# The same for the viewtype card.
ANY_VIEWTYPE = {
    "output": {
        name: {"text": "Made up.", "quote": "Made up.", "section_id": "section:0"}
        for name in VIEWTYPE_FIELDS
    },
    "input_tokens": 0,
    "output_tokens": 0,
}

NO_CONCEPTS = {"output": {"concepts": []}, "input_tokens": 0, "output_tokens": 0}


def ingest_real(tmp_path: Path, chapter: str) -> subprocess.CompletedProcess:
    script = tmp_path / "script.json"
    script.write_text(
        json.dumps(
            {
                "*": ANY_STYLE,
                "viewtype:module": ANY_VIEWTYPE,
                f"concepts:{chapter}": NO_CONCEPTS,
            }
        )
    )
    env = {
        **without_credentials(os.environ),
        "ARCH_AGENT_DATA": str(tmp_path),
        "ARCH_AGENT_SCRIPT": str(script),
        # The approved output is written beside the review file: keep it
        # out of the repo's own review/ folder.
        "ARCH_AGENT_REVIEW": str(tmp_path / "review"),
    }
    ingest = Path(sys.executable).parent / "ingest"
    return subprocess.run([str(ingest), chapter], env=env, capture_output=True, text=True)


def test_real_chapter_1_has_the_module_viewtype_card(tmp_path):
    result = ingest_real(tmp_path, "ch01")

    assert result.returncode == 0, result.stderr
    folder = tmp_path / "ingest" / "ch01"
    # The whole chapter is the viewtype: 1.1-1.5 follow its template.
    cards = json.loads((folder / "08_checked_viewtype_cards.json").read_text())
    assert [(c["id"], c["section_id"]) for c in cards] == [("viewtype:module", "section:1")]
    assert json.loads((folder / "08_checked_cards.json").read_text()) == []
    # The concepts and the viewtype card.
    assert "model calls: 2," in result.stdout


def test_real_chapter_2_is_ingested(tmp_path):
    result = ingest_real(tmp_path, "ch02")

    assert result.returncode == 0, result.stderr
    folder = tmp_path / "ingest" / "ch02"
    raw = json.loads((folder / "01_raw.json").read_text())
    clean = json.loads((folder / "02_clean.json").read_text())

    assert len(raw) == 73
    assert [page["page"] for page in clean] == list(range(1, 74))

    clean_text = "\n".join(page["text"] for page in clean)
    assert "learning.oreilly.com" not in clean_text
    assert not re.search(r"^\d{1,2}/\d{1,2}/\d{2}, .* [AP]M ", clean_text, re.M)

    raw_text = "\n".join(page["text"] for page in raw)
    raw_breaks = re.findall(r"\w+-\n\w+", raw_text)
    clean_breaks = re.findall(r"\w+-\n\w+", clean_text)
    assert len(clean_breaks) < len(raw_breaks) / 10

    sections = json.loads((folder / "03_sections.json").read_text())
    numbers = [section["number"] for section in sections]
    children = {number: [] for number in numbers}
    for number in numbers[1:]:
        children[number.rsplit(".", 1)[0]].append(number)

    # 2.1-2.6 are the six styles, each with the six-subsection template;
    # 2.7 and 2.8 are the checklist and the discussion questions. Further
    # reading (2.9) is dropped.
    assert children["2"] == [f"2.{n}" for n in range(1, 9)]
    for style in range(1, 7):
        assert children[f"2.{style}"] == [f"2.{style}.{n}" for n in range(1, 7)]
    for section in sections:
        assert section["text"] or children[section["number"]], section["id"]
    assert (tmp_path / "review" / "ch02.md").exists()

    # 46 figures and the 6 per-style summary tables, each with its picture
    # and its home section. The chapter-opening picture has no caption.
    figures = json.loads((folder / "04_figures.json").read_text())
    assert [f["id"] for f in figures if f["id"].startswith("fig:")] == [
        f"fig:2.{n}" for n in range(1, 47)
    ]
    assert sorted(f["id"] for f in figures if f["id"].startswith("table:")) == [
        f"table:2.{n}" for n in range(1, 7)
    ]
    for figure in figures:
        assert figure["image"] and (folder / figure["image"]).exists(), figure["id"]
        assert figure["section_id"], figure["id"]
    assert len(list((folder / "images").iterdir())) == len(figures)

    # One checklist of six bullets (one per style) and seven questions.
    checklists = json.loads((folder / "05_checklist.json").read_text())
    assert [(c["id"], c["section_id"]) for c in checklists] == [
        ("checklist:ch02", "section:2.7")
    ]
    assert len(checklists[0]["entries"]) == 6
    questions = json.loads((folder / "05_questions.json").read_text())
    assert [q["id"] for q in questions] == [f"question:ch02:{n}" for n in range(1, 8)]
    assert {q["section_id"] for q in questions} == {"section:2.8"}

    # Passages fit the embedder, point to a body section, and hold no caption.
    passages = json.loads((folder / "06_passages.json").read_text())
    body_ids = {
        s["id"]
        for s in json.loads((folder / "04_sections.json").read_text())
        if s["number"] not in ("2.7", "2.8")
    }
    assert passages
    for passage in passages:
        assert len(passage["text"].split()) <= 90, passage["id"]
        assert passage["section_id"] in body_ids, passage["id"]
        # With its label: body text may repeat a caption's words in a sentence.
        for figure in figures:
            kind = "Figure" if figure["id"].startswith("fig:") else "Table"
            labelled = f"{kind} {figure['number']} {figure['caption']}"
            assert labelled not in passage["text"], passage["id"]

    # Six styles, 2.6 Data Model included, though its titles break the
    # pattern of the others.
    cards = json.loads((folder / "08_checked_cards.json").read_text())
    assert [c["id"] for c in cards] == [f"style:2.{n}" for n in range(1, 7)]
    assert {c["viewtype_id"] for c in cards} == {"viewtype:module"}
    # Chapter 2 has no viewtype section of its own.
    assert json.loads((folder / "08_checked_viewtype_cards.json").read_text()) == []
    # The concepts, then one call per style.
    assert "model calls: 7," in result.stdout

    # Counts only: never print book text.
    print(f"\nline-end hyphens: {len(raw_breaks)} raw -> {len(clean_breaks)} left")
    print(f"sections: {len(sections)}")
    print(f"figures: {len(figures)}, mentioned: {sum(bool(f['mentioned_in']) for f in figures)}")
    print(f"passages: {len(passages)}")
