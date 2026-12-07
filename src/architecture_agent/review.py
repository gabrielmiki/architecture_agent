"""The `review` command: record the owner's verdicts on a chapter's items.

    review ch02                                   show the chapter's review state
    review ch02 approve style:2.4 concept:view    approve items as they are now
    review ch02 reject concept:pond               keep items out of the knowledge base
    review ch02 correct concept:view definition.text "My wording."
                                                  replace one text field with my wording

Each verdict is stored with the item's content hash, in review/<chapter>.yaml.
The command then rebuilds the review page, so it shows the new states.
"""

import argparse

from architecture_agent import config
from architecture_agent.ingest import STEPS, read_outputs, write_review_outputs
from architecture_agent.review_store import (
    ReviewError,
    Verdict,
    correct,
    judge,
    load_review,
    reviewed_items,
    save_review,
)


# What each action records about the items it names.
VERDICT_OF: dict[str, Verdict] = {"approve": "approved", "reject": "rejected"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Record verdicts on a chapter's items.")
    parser.add_argument("chapter", help="chapter id, e.g. ch02")
    actions = parser.add_subparsers(dest="action")
    for action, verdict in VERDICT_OF.items():
        command = actions.add_parser(action, help=f"mark items {verdict}")
        command.add_argument("ids", nargs="+", help="item ids, e.g. style:2.4")
    command = actions.add_parser("correct", help="replace a text field with your wording")
    command.add_argument("id", help="item id, e.g. concept:view")
    command.add_argument("field", help="the field's keys joined by dots: definition.text")
    command.add_argument("text", help="your wording")
    args = parser.parse_args()

    folder = config.data_path() / "ingest" / args.chapter
    outputs = read_outputs(folder, STEPS)
    items = reviewed_items(outputs)
    try:
        review = load_review(config.review_path(), args.chapter)
        # Every verdict is recorded in memory first: if one fails, none is saved.
        if args.action in VERDICT_OF:
            for item_id in args.ids:
                judge(review, items, item_id, VERDICT_OF[args.action])
        elif args.action == "correct":
            correct(review, items, args.id, args.field, args.text)
        if args.action:
            save_review(config.review_path(), args.chapter, review)
        page = write_review_outputs(args.chapter, outputs)
    except ReviewError as error:
        raise SystemExit(f"review: {error}")
    print(f"review page -> {page}")
