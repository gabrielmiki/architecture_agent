"""`load`: puts the reviewed chapters into the knowledge base.

The chapters are the made-up ones of the fixtures, ingested through the
scripted model and reviewed with the real `review` command. What was loaded
is read back through the backend contract, never through SQL.
"""

import pytest
import yaml

from architecture_agent.embedder import WordBagEmbedder
from architecture_agent.sqlite_backend import SqliteBackend
from conftest import approve_everything


@pytest.fixture
def reviewed(workspace, run_ingest, run_review):
    """Both chapters ingested and every item approved."""
    for chapter in ("ch02", "ch01"):
        assert run_ingest(chapter).returncode == 0
        approve_everything(workspace, run_review, chapter)


@pytest.fixture
def run_load(workspace, command_runner_for):
    return command_runner_for("load")


@pytest.fixture
def stored(workspace):
    """The knowledge base the command wrote, through the contract."""
    return SqliteBackend(workspace["data"] / "knowledge.sqlite", WordBagEmbedder())


def test_every_kind_of_item_is_loaded_and_fetched_by_its_id(reviewed, run_load, stored):
    result = run_load()

    assert result.returncode == 0, result.stderr
    assert stored.get("section:2.1.1")["title"] == "Overview"
    assert stored.get("passage:2.1.1:1")["section_id"] == "section:2.1.1"
    assert stored.get("style:2.1")["name"] == "Hedge Style"
    assert stored.get("viewtype:module")["section_id"] == "section:2.5"
    assert stored.get("concept:bed")["name"] == "bed"
    assert stored.get("fig:2.1")["section_id"] == "section:2.1.1"
    assert stored.get("checklist:ch02")["section_id"] == "section:2.3"
    assert stored.get("question:ch02:1")["number"] == 1
    assert stored.get("section:1.1") is not None  # the other chapter too


def test_a_rejected_item_is_never_loaded(reviewed, run_review, run_load, stored):
    run_review("ch02", "reject", "concept:bed")

    result = run_load()

    assert result.returncode == 0, result.stderr
    assert stored.get("concept:bed") is None
    assert stored.get("concept:pond") is not None


def test_the_owners_correction_is_what_is_loaded(reviewed, run_review, run_load, stored):
    run_review("ch02", "correct", "concept:bed", "definition.text", "A patch of soil.")

    run_load()

    [definition] = stored.get("concept:bed")["definitions"]
    assert definition["definition"]["text"] == "A patch of soil."


def test_a_chapter_with_a_pending_item_is_refused(workspace, run_ingest, run_review, run_load, stored):
    assert run_ingest("ch02").returncode == 0
    approve_everything(workspace, run_review, "ch02")
    run_review("ch02", "reject", "concept:bed")  # a verdict of its own
    assert run_ingest("ch01").returncode == 0  # nothing of ch01 is reviewed

    result = run_load()

    assert result.returncode != 0
    assert "ch01 still has" in result.stderr
    assert "pending or changed" in result.stderr
    assert not (workspace["data"] / "knowledge.sqlite").exists()


def test_a_chapter_with_a_changed_item_is_refused(workspace, reviewed, run_load):
    review_file = workspace["review"] / "ch02.yaml"
    verdicts = yaml.safe_load(review_file.read_text())
    verdicts["concept:bed"]["hash"] = "000000000000"  # the item is not what was judged
    review_file.write_text(yaml.safe_dump(verdicts))

    result = run_load()

    assert result.returncode != 0
    assert "concept:bed" in result.stderr


def test_a_concept_of_two_chapters_is_loaded_once_with_both_definitions(
    reviewed, run_load, stored
):
    run_load()

    hedge = stored.get("concept:hedge")
    assert [d["chapter"] for d in hedge["definitions"]] == ["ch01", "ch02"]
    assert [d["sections"] for d in hedge["definitions"]] == [
        ["section:1.1"],
        ["section:2.1.1", "section:2.1.3", "section:2.1.5"],  # "hedgerow" was merged into it
    ]
    assert hedge["definitions"][0]["definition"]["text"] == "A hedge by a field."
    assert hedge["definitions"][1]["definition"]["text"] == "A row of bushes."


def test_a_concept_of_one_chapter_has_one_definition(reviewed, run_load, stored):
    run_load()

    assert [d["chapter"] for d in stored.get("concept:lawn")["definitions"]] == ["ch01"]


def test_loading_twice_gives_the_same_content(reviewed, run_load, stored):
    run_load()
    first = [stored.get(i) for i in ("concept:hedge", "section:2.1.1", "style:2.1", "fig:2.1")]

    run_load()

    assert [stored.get(i) for i in ("concept:hedge", "section:2.1.1", "style:2.1", "fig:2.1")] == first


def test_an_item_no_longer_approved_is_gone_after_a_reload(
    reviewed, run_review, run_load, stored
):
    run_load()
    assert stored.get("concept:bed") is not None

    run_review("ch02", "reject", "concept:bed")
    run_load()

    assert stored.get("concept:bed") is None


def test_only_the_named_chapters_are_loaded(reviewed, run_load, stored):
    result = run_load("ch02")

    assert result.returncode == 0, result.stderr
    assert stored.get("section:2.1.1") is not None
    assert stored.get("section:1.1") is None
    assert [d["chapter"] for d in stored.get("concept:hedge")["definitions"]] == ["ch02"]


def test_a_chapter_not_ingested_is_refused(workspace, run_load):
    result = run_load("ch02")

    assert result.returncode != 0
    assert "not ingested" in result.stderr


def test_without_an_ingested_chapter_nothing_is_loaded(workspace, run_load):
    result = run_load()

    assert result.returncode != 0
    assert "no chapter is ingested" in result.stderr


def test_loaded_passages_can_be_searched_by_meaning(reviewed, run_load, stored):
    run_load()

    [best, *_] = stored.search("What keeps the goats out of the garden?", k=3)

    assert best["section_id"] == "section:2.1.3"
    assert best["id"].startswith("passage:2.1.3:")


def test_a_passage_the_model_would_cut_short_is_warned_about(reviewed, run_load):
    result = run_load()

    assert result.returncode == 0, result.stderr
    # Section 2.1.2 has one sentence of more than 90 words: it cannot be split.
    assert "warning: passage:2.1.2:" in result.stderr
    assert "90 tokens" in result.stderr
    assert "passage:2.1.1:1" not in result.stderr


def test_no_warning_when_every_passage_fits(reviewed, run_load):
    result = run_load("ch01")

    assert result.returncode == 0, result.stderr
    assert "warning" not in result.stderr


def test_an_unknown_embedder_is_refused(reviewed, command_runner_for):
    result = command_runner_for("load", ARCH_AGENT_EMBEDDER="nonsense")()

    assert result.returncode != 0
    assert "ARCH_AGENT_EMBEDDER must be one of" in result.stderr


# --- How-to notes -----------------------------------------------------------


def write_note(workspace, name, text):
    workspace["notes"].mkdir(exist_ok=True)
    (workspace["notes"] / f"{name}.md").write_text(text)


def test_every_note_file_is_loaded_with_its_title_and_text(workspace, reviewed, run_load, stored):
    write_note(workspace, "comparing-styles", "# Comparing styles\n\nStart with their relations.\n")
    write_note(workspace, "short-answers", "# Short answers\n\nAnswer in three sentences.\n")

    result = run_load()

    assert result.returncode == 0, result.stderr
    assert stored.notes() == [
        {
            "id": "note:comparing-styles",
            "title": "Comparing styles",
            "text": "Start with their relations.",
        },
        {
            "id": "note:short-answers",
            "title": "Short answers",
            "text": "Answer in three sentences.",
        },
    ]
    assert "2 notes" in result.stdout


def test_without_a_notes_folder_nothing_is_wrong(workspace, reviewed, run_load, stored):
    result = run_load()

    assert result.returncode == 0, result.stderr
    assert stored.notes() == []


def test_a_note_removed_from_the_folder_is_gone_after_a_reload(workspace, reviewed, run_load, stored):
    write_note(workspace, "comparing-styles", "# Comparing styles\n\nStart with their relations.\n")
    run_load()

    (workspace["notes"] / "comparing-styles.md").unlink()
    run_load()

    assert stored.notes() == []


@pytest.mark.parametrize(
    "text, problem",
    [
        ("Start with their relations.\n", "first line must be a title"),
        ("# Comparing styles\n", "has no text"),
    ],
)
def test_a_note_without_a_title_or_text_is_refused_by_name(
    workspace, reviewed, run_load, stored, text, problem
):
    write_note(workspace, "comparing-styles", "# Fine\n\nA good note.\n")
    run_load()
    write_note(workspace, "bad-one", text)

    result = run_load()

    assert result.returncode != 0
    assert "bad-one.md" in result.stderr
    assert problem in result.stderr
    assert [note["id"] for note in stored.notes()] == ["note:comparing-styles"]  # all or nothing
