"""The `sessions` command: list the study sessions and what was asked in each.

    uv run sessions

A session begins when `ask --session NAME` is first used with a new name.
"""

from architecture_agent import config
from architecture_agent.stages.stage_02_memory import open_memory


def main() -> None:
    if not config.knowledge_path().exists():
        # Nothing was loaded, so nothing was asked: do not make the file, or
        # `ask` would take an empty database for a loaded knowledge base.
        print("no sessions yet")
        return
    backend = open_memory()
    names = backend.sessions()
    if not names:
        print("no sessions yet")
    for name in names:
        print(name)
        for number, turn in enumerate(backend.turns(name), start=1):
            print(f"  {number}. {turn['question']}")
