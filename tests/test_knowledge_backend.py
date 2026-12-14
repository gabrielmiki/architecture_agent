"""The storage backend contract (ADR 0001): what any backend must do, SQLite
now and Oracle at Stage 6.

Every test takes the `backend` fixture and goes through the contract only
(`load` and `get`). To run the suite against another backend, add it to
BACKENDS. The knowledge base here is made up: it holds no book text.
"""

import pytest

from architecture_agent.knowledge_base import KINDS, KnowledgeError
from architecture_agent.sqlite_backend import SqliteBackend


def sqlite_backend(tmp_path):
    return SqliteBackend(tmp_path / "knowledge.sqlite")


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
