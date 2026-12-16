"""Skills: short Markdown files the agent's job is done by, kept in `skills/`
and committed.

A skill file is a one-line description, then its text. Its name comes from its
file name: `explain-a-style.md` is `skill:explain-a-style`. The prompt carries
only each skill's name and description; the text is loaded when the skill is
chosen (Stage 4).
"""

from pathlib import Path

from architecture_agent import config
from architecture_agent.knowledge_base import Item


class SkillError(Exception):
    """A skill file that cannot be used."""


def read_skills() -> list[Item]:
    """Every skill of the skills folder, in file name order; none if there is no folder."""
    folder = config.skills_path()
    if not folder.is_dir():
        return []
    return [read_skill(path) for path in sorted(folder.glob("*.md"))]


def read_skill(path: Path) -> Item:
    first_line, _, rest = path.read_text().partition("\n")
    description = first_line.strip()
    if not description:
        raise SkillError(f"{path.name}: the first line must describe the skill in one sentence")
    text = rest.strip()
    if not text:
        raise SkillError(f"{path.name} has no text after its description")
    return {"id": f"skill:{path.stem}", "name": path.stem, "description": description, "text": text}
