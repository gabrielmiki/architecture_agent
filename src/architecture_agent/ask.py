"""The `ask` command: runs the newest stage, or the one `--stage` names.

    uv run ask "What is a viewtype?"
    uv run ask --stage 1 "What is a viewtype?"
    uv run ask --stage 2 "What is a viewtype?"
    uv run ask --session layers "And how does it differ from a style?"

What follows the stage is the stage's own: see its module for the options.
"""

import argparse
from collections.abc import Callable

from architecture_agent.stages import (
    stage_01_single_turn,
    stage_02_memory,
    stage_03_semantic_layer,
    stage_04_skills,
)

# The stages, by number; the last is the newest.
STAGES: dict[int, Callable[[list[str]], None]] = {
    1: stage_01_single_turn.main,
    2: stage_02_memory.main,
    3: stage_03_semantic_layer.main,
    4: stage_04_skills.main,
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ask a question: the newest stage answers, unless --stage says otherwise.",
        usage="ask [--stage N] [stage options] question",
    )
    parser.add_argument("--stage", type=int, choices=STAGES, default=max(STAGES))
    args, rest = parser.parse_known_args()
    STAGES[args.stage](rest)
