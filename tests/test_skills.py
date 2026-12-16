"""Skills: short Markdown files in `skills/` that tell the model how to do one
job. The first line of a file is its description; the rest is its text.
"""

import pytest

from architecture_agent import config
from architecture_agent.skills import SkillError, read_skills


@pytest.fixture
def skills_folder(tmp_path, monkeypatch):
    folder = tmp_path / "skills"
    folder.mkdir()
    monkeypatch.setenv("ARCH_AGENT_SKILLS", str(folder))
    return folder


def test_a_skill_is_its_file_name_its_first_line_and_the_rest(skills_folder):
    (skills_folder / "explain-a-style.md").write_text("Explain one style.\n\nFollow the card.\n")

    [skill] = read_skills()

    assert skill == {
        "id": "skill:explain-a-style",
        "name": "explain-a-style",
        "description": "Explain one style.",
        "text": "Follow the card.",
    }


def test_skills_come_in_file_name_order(skills_folder):
    (skills_folder / "b.md").write_text("Second.\n\nText b.")
    (skills_folder / "a.md").write_text("First.\n\nText a.")

    assert [s["name"] for s in read_skills()] == ["a", "b"]


def test_no_skills_folder_gives_no_skills(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCH_AGENT_SKILLS", str(tmp_path / "missing"))

    assert read_skills() == []


@pytest.mark.parametrize("content", ["", "\n\nText only after blank lines.", "Only a description."])
def test_a_file_without_a_description_or_without_text_is_named_in_the_error(skills_folder, content):
    (skills_folder / "broken.md").write_text(content)

    with pytest.raises(SkillError, match="broken.md"):
        read_skills()


def test_the_committed_explain_a_style_skill_names_every_field_of_a_style_card():
    assert config.skills_path() == config.REPO_ROOT / "skills"  # the tests set no override here

    [skill] = [s for s in read_skills() if s["name"] == "explain-a-style"]

    for field in (
        "elements", "relations", "properties", "purpose", "notations", "relation_to_other_styles"
    ):
        assert field in str(skill["text"])


def test_the_committed_compare_skill_says_what_to_put_side_by_side():
    [skill] = [s for s in read_skills() if s["name"] == "compare-styles-or-views"]

    text = str(skill["text"])
    for part in ("share", "differ", "relation_to_other_styles", "relation_to_other_views"):
        assert part in text
