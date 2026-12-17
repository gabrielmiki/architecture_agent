"""The SQLite knowledge backend: every item is a row, its JSON keyed by its id.

Passages are also embedded, and their vectors kept in a `sqlite-vec` table,
so a question can be matched to the closest passages.
"""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import sqlite_vec

from architecture_agent.embedder import Embedder
from architecture_agent.knowledge_base import (
    Hit,
    Item,
    KnowledgeBase,
    Turn,
    require_unique_ids,
)


class SqliteBackend:
    def __init__(self, path: Path, embedder: Embedder):
        self.path = path
        self.embedder = embedder

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path)
        db.enable_load_extension(True)
        sqlite_vec.load(db)
        db.enable_load_extension(False)
        return db

    def load(self, knowledge: KnowledgeBase) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        require_unique_ids(knowledge)
        rows = [
            (item["id"], kind, json.dumps(item, ensure_ascii=False))
            for kind, items in knowledge.items()
            for item in items
        ]
        passages = knowledge.get("passages", [])
        vectors = self.embedder.embed([str(passage["text"]) for passage in passages])
        with closing(self.connect()) as db:
            with db:  # one transaction: it is rolled back if anything fails
                db.execute(
                    "CREATE TABLE IF NOT EXISTS items"
                    " (id TEXT PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL)"
                )
                db.execute("DELETE FROM items")
                db.executemany("INSERT INTO items (id, kind, body) VALUES (?, ?, ?)", rows)
                # Dropped and made again: the vectors' length is the embedder's.
                db.execute("DROP TABLE IF EXISTS passage_vectors")
                db.execute(
                    "CREATE VIRTUAL TABLE passage_vectors USING vec0("
                    f"id TEXT PRIMARY KEY, embedding float[{self.embedder.dimensions}]"
                    " distance_metric=cosine)"
                )
                db.executemany(
                    "INSERT INTO passage_vectors (id, embedding) VALUES (?, ?)",
                    [
                        (passage["id"], sqlite_vec.serialize_float32(vector))
                        for passage, vector in zip(passages, vectors)
                    ],
                )

    def get(self, item_id: str) -> Item | None:
        with closing(self.connect()) as db:
            row = db.execute("SELECT body FROM items WHERE id = ?", (item_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def notes(self) -> list[Item]:
        with closing(self.connect()) as db:
            rows = db.execute("SELECT body FROM items WHERE kind = 'notes' ORDER BY id").fetchall()
        return [json.loads(body) for (body,) in rows]

    def concepts(self) -> list[Item]:
        with closing(self.connect()) as db:
            rows = db.execute("SELECT body FROM items WHERE kind = 'concepts' ORDER BY id").fetchall()
        return [json.loads(body) for (body,) in rows]

    def cards(self) -> list[Item]:
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT body FROM items WHERE kind IN ('style_cards', 'viewtype_cards') ORDER BY id"
            ).fetchall()
        return [json.loads(body) for (body,) in rows]

    def questions(self, chapter: str) -> list[Item]:
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT body FROM items WHERE kind = 'questions' AND id LIKE ?",
                (f"question:{chapter}:%",),
            ).fetchall()
        return sorted((json.loads(body) for (body,) in rows), key=lambda q: q["number"])

    def search(self, question: str, k: int) -> list[Hit]:
        [vector] = self.embedder.embed([question])
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT passage_vectors.id, passage_vectors.distance, items.body"
                " FROM passage_vectors JOIN items ON items.id = passage_vectors.id"
                " WHERE embedding MATCH ? AND k = ?"
                " ORDER BY distance",
                (sqlite_vec.serialize_float32(vector), k),
            ).fetchall()
        return [
            {
                "id": passage_id,
                "score": 1 - distance,
                "section_id": json.loads(body)["section_id"],
            }
            for passage_id, distance, body in rows
        ]

    def save_turn(self, session: str, turn: Turn) -> None:
        with closing(self.connect()) as db:
            with db:
                self.make_turns_table(db)
                db.execute(
                    "INSERT INTO turns (session, body) VALUES (?, ?)",
                    (session, json.dumps(turn, ensure_ascii=False)),
                )

    def turns(self, session: str) -> list[Turn]:
        with closing(self.connect()) as db:
            self.make_turns_table(db)
            rows = db.execute(
                "SELECT body FROM turns WHERE session = ? ORDER BY id", (session,)
            ).fetchall()
        return [json.loads(body) for (body,) in rows]

    def sessions(self) -> list[str]:
        with closing(self.connect()) as db:
            self.make_turns_table(db)
            rows = db.execute(
                "SELECT session FROM turns GROUP BY session ORDER BY MIN(id)"
            ).fetchall()
        return [session for (session,) in rows]

    def make_turns_table(self, db: sqlite3.Connection) -> None:
        # Not touched by `load`, so the sessions outlast a reload.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db.execute(
            "CREATE TABLE IF NOT EXISTS turns"
            " (id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL, body TEXT NOT NULL)"
        )
