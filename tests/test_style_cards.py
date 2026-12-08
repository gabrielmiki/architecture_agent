"""Tests for the style cards and their quote check, through the `ingest` command.

The model is the scripted responder (see conftest), so these run offline.
"""

import json

import jsonschema

from architecture_agent.style_cards import CARD_SCHEMA
from conftest import HEDGE_CARD


def read_step_file(workspace, name: str):
    return json.loads((workspace["data"] / "ingest" / "ch02" / name).read_text())


def test_the_fixture_style_gets_a_card_that_follows_the_schema(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    cards = read_step_file(workspace, "07_cards.json")
    # Only 2.1 has the six template subsections: 2.2 Pond Style has none.
    assert [card["id"] for card in cards] == ["style:2.1"]
    card = cards[0]
    assert card["name"] == "Hedge Style"
    assert card["viewtype_id"] == "viewtype:module"
    assert card["section_id"] == "section:2.1"
    jsonschema.validate(card["fields"], CARD_SCHEMA)
    assert card["fields"] == HEDGE_CARD


def test_every_quote_passes_its_check_except_the_invented_one(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    [card] = read_step_file(workspace, "08_checked_cards.json")
    checks = {name: field["check"] for name, field in card["fields"].items()}
    # properties crosses a line break and notations writes a hyphen the
    # cleaner removed: both still pass. The invented quote fails, and its
    # field is kept with everything the model wrote.
    assert checks == {
        "elements": "passed",
        "relations": "passed",
        "properties": "passed",
        "purpose": "passed",
        "notations": "passed",
        "relation_to_other_styles": "failed",
    }
    failed = card["fields"]["relation_to_other_styles"]
    assert failed["quote"] == HEDGE_CARD["relation_to_other_styles"]["quote"]


def test_a_quote_must_be_in_the_section_it_cites(workspace, run_ingest):
    run_ingest("ch02")
    cards_file = workspace["data"] / "ingest" / "ch02" / "07_cards.json"
    cards = json.loads(cards_file.read_text())
    # A real quote from 2.1.3, said to come from 2.1.2.
    cards[0]["fields"]["elements"]["quote"] = "A hedge keeps the goats out."
    cards_file.write_text(json.dumps(cards))

    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    [card] = read_step_file(workspace, "08_checked_cards.json")
    assert card["fields"]["elements"]["check"] == "failed"
    assert card["fields"]["purpose"]["check"] == "passed"


def test_a_line_break_next_to_a_dash_does_not_fail_a_quote(workspace, run_ingest):
    run_ingest("ch02")
    # The book breaks a line just before an em dash ("module\n—the parent");
    # the model quotes it without the space the line break leaves behind.
    sections_file = workspace["data"] / "ingest" / "ch02" / "04_sections.json"
    sections = json.loads(sections_file.read_text())
    purpose = next(s for s in sections if s["id"] == "section:2.1.3")
    purpose["text"] += "\nA hedge—the oldest\n—keeps goats out."
    sections_file.write_text(json.dumps(sections))
    cards_file = workspace["data"] / "ingest" / "ch02" / "07_cards.json"
    cards = json.loads(cards_file.read_text())
    cards[0]["fields"]["purpose"]["quote"] = "A hedge—the oldest—keeps goats out."
    cards_file.write_text(json.dumps(cards))

    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    [card] = read_step_file(workspace, "08_checked_cards.json")
    assert card["fields"]["purpose"]["check"] == "passed"


def test_the_run_prints_the_cost_of_its_model_calls(run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    # Three calls: the concepts (3000 in, 400 out), the viewtype card (800,
    # 200) and the style card (1200, 300). At Sonnet 5.5's $2 and $10 per
    # million: 5000 input tokens cost 0.0100, 900 output tokens 0.0090.
    assert (
        "model calls: 3, $0.0190 (5000 input tokens, 900 output tokens)"
        in result.stdout.splitlines()
    )


def test_re_running_from_a_later_step_makes_no_model_calls(workspace, run_ingest):
    run_ingest("ch02")
    # With no script, a model call would fail: the command has no credentials.
    workspace["script"].write_text("{}")

    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    assert "model calls: 0, $0.0000 (0 input tokens, 0 output tokens)" in result.stdout
    assert read_step_file(workspace, "08_checked_cards.json")[0]["id"] == "style:2.1"


def test_review_page_shows_cards_with_quotes_and_highlights_failed_checks(
    workspace, run_ingest
):
    run_ingest("ch02")

    lines = (workspace["data"] / "review" / "ch02.md").read_text().splitlines()
    assert "- Style cards: 1 (1 failed quote check)" in lines
    start = lines.index("## Style cards")
    cards = lines[start : lines.index("## Concepts")]
    assert "### style:2.1 Hedge Style (viewtype:module) · pending" in cards
    # Each field: its name and text, then its quote and where it comes from.
    purpose = cards.index("**Purpose**: Keeping goats out.")
    assert cards[purpose + 2] == "> A hedge keeps the goats out. (2.1.3)"
    failed = cards.index("**Relation to other styles**: A kind of fence.")
    assert cards[failed + 2] == "> A hedge is the oldest kind of fence. (2.1.5)"
    assert cards[failed + 4] == "**⚠ Quote not found in 2.1.5.**"
    # Only the failed field carries the warning.
    assert sum(line.startswith("**⚠") for line in cards) == 1
