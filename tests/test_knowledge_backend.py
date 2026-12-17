"""The storage backend contract (ADR 0001): what any backend must do, SQLite
now and Oracle at Stage 6.

Every test takes the `backend` fixture and goes through the contract only
(`load` and `get`). To run the suite against another backend, add it to
BACKENDS. The knowledge base here is made up: it holds no book text.
"""

import pytest

from architecture_agent.embedder import WordBagEmbedder
from architecture_agent.knowledge_base import KINDS, KnowledgeError
from architecture_agent.sqlite_backend import SqliteBackend


def sqlite_backend(tmp_path):
    # The stand-in embedder: no model weights, so the suite runs offline.
    return SqliteBackend(tmp_path / "knowledge.sqlite", WordBagEmbedder())


BACKENDS = [pytest.param(sqlite_backend, id="sqlite")]


@pytest.fixture(params=BACKENDS)
def backend(request, tmp_path):
    return request.param(tmp_path)


# One made-up item of every kind, as the pipeline shapes them.
KNOWLEDGE = {
    "sections": [
        {
            "id": "section:9.1",
            "number": "9.1",
            "title": "Moss",
            "parent_id": None,
            "text": "Moss grows on stones.",
        }
    ],
    "passages": [
        {
            "id": "passage:9.1:1",
            "section_id": "section:9.1",
            "text": "9.1 Moss\nMoss grows on stones.",
        }
    ],
    "viewtype_cards": [{"id": "viewtype:rock", "name": "Rock Views", "section_id": "section:9.1"}],
    "style_cards": [
        {"id": "style:9.1", "name": "Moss Style", "viewtype_id": "viewtype:rock"}
    ],
    "concepts": [
        {
            "id": "concept:moss",
            "name": "moss",
            "definitions": [
                {
                    "chapter": "ch09",
                    "synonyms": [],
                    "definition": {"text": "A soft plant.", "quote": "Moss grows"},
                    "sections": ["section:9.1"],
                }
            ],
        }
    ],
    "figures": [{"id": "fig:9.1", "caption": "A stone", "section_id": "section:9.1"}],
    "checklists": [{"id": "checklist:ch09", "entries": ["Water the moss."]}],
    "questions": [{"id": "question:ch09:1", "number": 1, "text": "Why moss?"}],
    "notes": [{"id": "note:water", "title": "Water first", "text": "Start with the water."}],
}


def test_every_kind_of_item_can_be_fetched_by_its_id(backend):
    assert set(KNOWLEDGE) == set(KINDS)

    backend.load(KNOWLEDGE)

    for items in KNOWLEDGE.values():
        for item in items:
            assert backend.get(item["id"]) == item


def test_an_id_that_was_never_loaded_gives_nothing(backend):
    backend.load(KNOWLEDGE)

    assert backend.get("section:0.0") is None


def test_loading_twice_gives_the_same_content(backend):
    backend.load(KNOWLEDGE)
    backend.load(KNOWLEDGE)

    for items in KNOWLEDGE.values():
        for item in items:
            assert backend.get(item["id"]) == item


def test_an_item_left_out_of_a_later_load_is_gone(backend):
    backend.load(KNOWLEDGE)
    without_the_figure = {**KNOWLEDGE, "figures": []}

    backend.load(without_the_figure)

    assert backend.get("fig:9.1") is None
    assert backend.get("section:9.1") == KNOWLEDGE["sections"][0]


def test_a_changed_item_is_replaced_by_its_new_content(backend):
    backend.load(KNOWLEDGE)
    corrected = {**KNOWLEDGE, "questions": [{"id": "question:ch09:1", "number": 1, "text": "Why lichen?"}]}

    backend.load(corrected)

    assert backend.get("question:ch09:1")["text"] == "Why lichen?"


def test_two_items_with_one_id_are_refused_and_the_stored_knowledge_stays(backend):
    backend.load(KNOWLEDGE)
    twice = {**KNOWLEDGE, "figures": [KNOWLEDGE["figures"][0], KNOWLEDGE["figures"][0]]}

    with pytest.raises(KnowledgeError, match="fig:9.1"):
        backend.load({**twice, "questions": []})

    assert backend.get("question:ch09:1") == KNOWLEDGE["questions"][0]


# --- Search by meaning ------------------------------------------------------

# Three passages, each about one thing. The stand-in embedder matches shared
# words, so each question below is written to share words with one passage.
PASSAGES = {
    "passages": [
        {
            "id": "passage:9.1:1",
            "section_id": "section:9.1",
            "text": "9.1 Moss\nMoss grows on damp stones in the shade.",
        },
        {
            "id": "passage:9.2:1",
            "section_id": "section:9.2",
            "text": "9.2 Ferns\nFerns unroll their young leaves in spring.",
        },
        {
            "id": "passage:9.3:1",
            "section_id": "section:9.3",
            "text": "9.3 Lichen\nLichen is a partnership of fungus and algae on bare rock.",
        },
    ]
}


def test_a_question_brings_back_the_passage_and_section_that_answer_it(backend):
    backend.load(PASSAGES)

    [best, *_] = backend.search("Where does moss grow on damp stones?", k=3)

    assert best["id"] == "passage:9.1:1"
    assert best["section_id"] == "section:9.1"
    assert 0 < best["score"] <= 1


def test_hits_come_closest_first_and_k_limits_how_many(backend):
    backend.load(PASSAGES)

    hits = backend.search("Which fungus and algae live on bare rock?", k=3)

    assert hits[0]["section_id"] == "section:9.3"
    scores = [hit["score"] for hit in hits]
    assert scores == sorted(scores, reverse=True)
    assert len(backend.search("Which fungus and algae live on bare rock?", k=2)) == 2


def test_a_passage_left_out_of_a_later_load_is_no_longer_found(backend):
    backend.load(PASSAGES)
    without_moss = {"passages": PASSAGES["passages"][1:]}

    backend.load(without_moss)

    ids = [hit["id"] for hit in backend.search("Where does moss grow on damp stones?", k=3)]
    assert "passage:9.1:1" not in ids
    assert len(ids) == 2


def test_a_knowledge_base_without_passages_finds_nothing(backend):
    backend.load({"sections": KNOWLEDGE["sections"]})

    assert backend.search("Where does moss grow?", k=3) == []


# --- Study sessions (episodic memory) ---------------------------------------


def turn(question, answer="An answer.", cited=()):
    return {"question": question, "answer": answer, "cited_sections": list(cited)}


def test_a_saved_turn_is_read_back_whole(backend):
    saved = turn("What is moss?", "A soft plant.", ["section:9.1"])

    backend.save_turn("garden", saved)

    assert backend.turns("garden") == [saved]


def test_turns_come_back_oldest_first_and_only_from_their_session(backend):
    backend.save_turn("garden", turn("first"))
    backend.save_turn("rocks", turn("elsewhere"))
    backend.save_turn("garden", turn("second"))

    assert [t["question"] for t in backend.turns("garden")] == ["first", "second"]
    assert [t["question"] for t in backend.turns("rocks")] == ["elsewhere"]


def test_a_session_nobody_used_has_no_turns(backend):
    assert backend.turns("never") == []
    assert backend.sessions() == []


def test_sessions_are_listed_in_the_order_they_began(backend):
    backend.save_turn("garden", turn("a"))
    backend.save_turn("rocks", turn("b"))
    backend.save_turn("garden", turn("c"))

    assert backend.sessions() == ["garden", "rocks"]


def test_sessions_stay_when_the_knowledge_base_is_loaded_again(backend):
    backend.save_turn("garden", turn("What is moss?"))

    backend.load(KNOWLEDGE)
    backend.load({"sections": []})

    assert [t["question"] for t in backend.turns("garden")] == ["What is moss?"]


def test_a_refused_load_leaves_the_sessions(backend):
    backend.save_turn("garden", turn("What is moss?"))
    twice = {"figures": [KNOWLEDGE["figures"][0], KNOWLEDGE["figures"][0]]}

    with pytest.raises(KnowledgeError):
        backend.load(twice)

    assert len(backend.turns("garden")) == 1


# --- How-to notes (procedural memory) ---------------------------------------

NOTES = {
    "notes": [
        {"id": "note:water", "title": "Water first", "text": "Start with the water."},
        {"id": "note:shade", "title": "Mind the shade", "text": "Say where the shade falls."},
    ]
}


def test_every_note_is_read_back_whole_in_the_order_of_its_id(backend):
    water, shade = NOTES["notes"]
    backend.load({"notes": [water, shade]})

    assert backend.notes() == [shade, water]  # "note:shade" comes before "note:water"


def test_a_knowledge_base_without_notes_has_none(backend):
    backend.load({"sections": KNOWLEDGE["sections"]})

    assert backend.notes() == []


def test_a_note_left_out_of_a_later_load_is_gone(backend):
    backend.load(NOTES)

    backend.load({"notes": NOTES["notes"][:1]})

    assert backend.notes() == NOTES["notes"][:1]
    assert backend.get("note:shade") is None


# --- Concepts (the semantic layer reads them all) ----------------------------


def test_every_concept_is_read_back_whole_in_the_order_of_its_id(backend):
    moss = KNOWLEDGE["concepts"][0]
    lichen = {**moss, "id": "concept:lichen", "name": "lichen"}
    backend.load({"concepts": [moss, lichen]})

    assert backend.concepts() == [lichen, moss]  # "concept:lichen" comes before "concept:moss"


def test_a_knowledge_base_without_concepts_has_none(backend):
    backend.load({"notes": NOTES["notes"]})

    assert backend.concepts() == []


# --- Cards (the semantic layer reads them all) -------------------------------


def test_every_style_and_viewtype_card_is_read_back_whole_in_the_order_of_its_id(backend):
    backend.load({"style_cards": KNOWLEDGE["style_cards"], "viewtype_cards": KNOWLEDGE["viewtype_cards"]})

    # "style:9.1" comes before "viewtype:rock"
    assert backend.cards() == [*KNOWLEDGE["style_cards"], *KNOWLEDGE["viewtype_cards"]]


def test_a_knowledge_base_without_cards_has_none(backend):
    backend.load({"notes": NOTES["notes"]})

    assert backend.cards() == []


# --- A chapter's discussion questions -----------------------------------------


def test_a_chapters_questions_come_in_the_order_the_chapter_numbers_them(backend):
    question = lambda chapter, number: {
        "id": f"question:{chapter}:{number}", "number": number, "text": f"Q{number} of {chapter}"
    }
    backend.load({**KNOWLEDGE, "questions": [question("ch09", 10), question("ch09", 2), question("ch1", 1)]})

    assert [q["number"] for q in backend.questions("ch09")] == [2, 10]
    assert backend.questions("ch1") == [question("ch1", 1)]


def test_a_chapter_with_no_questions_gives_none(backend):
    backend.load(KNOWLEDGE)

    assert backend.questions("ch42") == []
