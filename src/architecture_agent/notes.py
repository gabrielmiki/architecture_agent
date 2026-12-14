"""How-to notes (procedural memory): short Markdown files the owner writes
about how the agent should work, kept in `notes/` and committed.

A note is a title line, `# Comparing two styles`, then its text. Its id comes
from its file name: `comparing-two-styles.md` is `note:comparing-two-styles`.
"""

from pathlib import Path

from architecture_agent import config
from architecture_agent.knowledge_base import Item


class NoteError(Exception):
    """A note file that cannot be used."""


def read_notes() -> list[Item]:
    """Every note of the notes folder, in file name order; none if there is no folder."""
    folder = config.notes_path()
    if not folder.is_dir():
        return []
    return [read_note(path) for path in sorted(folder.glob("*.md"))]


def read_note(path: Path) -> Item:
    first_line, _, rest = path.read_text().partition("\n")
    title = first_line.removeprefix("# ").strip() if first_line.startswith("# ") else ""
    if not title:
        raise NoteError(f"{path.name}: the first line must be a title, such as `# My note`")
    text = rest.strip()
    if not text:
        raise NoteError(f"{path.name} has no text after its title")
    return {"id": f"note:{path.stem}", "title": title, "text": text}
