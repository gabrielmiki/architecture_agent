"""The SQLite knowledge backend: every item is a row, its JSON keyed by its id.

The vector extension joins at #18, when passages are embedded.
"""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from architecture_agent.knowledge_base import Item, KnowledgeBase, require_unique_ids


class SqliteBackend:
    def __init__(self, path: Path):
        self.path = path

    def load(self, knowledge: KnowledgeBase) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        require_unique_ids(knowledge)
        rows = [
            (item["id"], kind, json.dumps(item, ensure_ascii=False))
            for kind, items in knowledge.items()
            for item in items
        ]
        with closing(sqlite3.connect(self.path)) as db:
            with db:  # one transaction: it is rolled back if anything fails
                db.execute(
                    "CREATE TABLE IF NOT EXISTS items"
                    " (id TEXT PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL)"
                )
                db.execute("DELETE FROM items")
                db.executemany("INSERT INTO items (id, kind, body) VALUES (?, ?, ?)", rows)

    def get(self, item_id: str) -> Item | None:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT body FROM items WHERE id = ?", (item_id,)).fetchone()
        return json.loads(row[0]) if row else None
