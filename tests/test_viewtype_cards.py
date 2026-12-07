"""Tests for the viewtype card, through the `ingest` command.

The fixture's 2.5 Garden Views follows the viewtype template. The model is
the scripted responder (see conftest), so these run offline.
"""

import json

import jsonschema

from architecture_agent.viewtype_cards import VIEWTYPE_CARD_SCHEMA
from conftest import GARDEN_VIEWTYPE_CARD


def read_step_file(workspace, name: str):
    return json.loads((workspace["data"] / "ingest" / "ch02" / name).read_text())


def test_the_fixture_viewtype_section_gets_a_viewtype_card(workspace, run_ingest):
    result = run_ingest("ch02")

    assert result.returncode == 0, result.stderr
    cards = read_step_file(workspace, "07_viewtype_cards.json")
    # The id comes from the catalogue: ch02's styles are module styles.
    assert [card["id"] for card in cards] == ["viewtype:module"]
    card = cards[0]
    assert card["name"] == "Garden Views"
    assert card["section_id"] == "section:2.5"
    jsonschema.validate(card["fields"], VIEWTYPE_CARD_SCHEMA)
    assert card["fields"] == GARDEN_VIEWTYPE_CARD
    # The styles are still style cards, not viewtype cards.
    assert [c["id"] for c in read_step_file(workspace, "07_cards.json")] == ["style:2.1"]


def test_every_viewtype_quote_is_checked(workspace, run_ingest):
    run_ingest("ch02")
    cards_file = workspace["data"] / "ingest" / "ch02" / "07_viewtype_cards.json"
    cards = json.loads(cards_file.read_text())
    # A real quote from 2.5.4, said to come from 2.5.3.
    cards[0]["fields"]["purpose"]["quote"] = "Draw each bed as a brown box."
    cards_file.write_text(json.dumps(cards))

    result = run_ingest("ch02", "--from-step", "8")

    assert result.returncode == 0, result.stderr
    [card] = read_step_file(workspace, "08_checked_viewtype_cards.json")
    checks = {name: field["check"] for name, field in card["fields"].items()}
    assert checks == {
        "elements": "passed",
        "relations": "passed",
        "properties": "passed",
        "purpose": "failed",
        "notations": "passed",
        "relation_to_other_views": "passed",
    }


def test_review_page_shows_the_viewtype_card_with_its_quotes(workspace, run_ingest):
    run_ingest("ch02")

    lines = (workspace["data"] / "review" / "ch02.md").read_text().splitlines()
    assert "- Viewtype cards: 1 (0 failed quote check)" in lines
    cards = lines[lines.index("## Viewtype cards") :]
    assert cards[cards.index("### viewtype:module Garden Views · pending") + 2] == (
        "**Elements**: Beds."
    )
    views = cards.index("**Relation to other views**: Shares a sheet with hedge views.")
    assert cards[views + 2] == (
        "> A garden view and a hedge view can share one sheet. (2.5.5)"
    )
