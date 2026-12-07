"""The lists that close every chapter of the book.

Each chapter ends with the same three sections: a summary checklist, numbered
discussion questions, and a further-reading list. The first two become items
of their own; further reading is dropped, since it only points to other books.
"""

import re

from architecture_agent.model import Checklist, DiscussionQuestion, Section

CHECKLIST_TITLE = "Summary Checklist"
QUESTIONS_TITLE = "Discussion Questions"
FURTHER_READING_TITLE = "For Further Reading"

BULLET = "\u2022"  # "•", the mark that starts each checklist entry

# A line that may start a question: "3. Suppose that ...".
QUESTION_START = re.compile(r"^(\d+)\. (.*)$")


def drop_further_reading(sections: list[Section]) -> list[Section]:
    """The section tree without the further-reading section and its subsections."""
    dropped = {s["id"] for s in sections if s["title"] == FURTHER_READING_TITLE}
    kept = []
    for section in sections:  # parents always come before their subsections
        if section["parent_id"] in dropped:
            dropped.add(section["id"])
        if section["id"] not in dropped:
            kept.append(section)
    return kept


def extract_checklist(chapter: str, sections: list[Section]) -> list[Checklist]:
    """The chapter's checklist as one item: a list with one entry per bullet.

    The list is empty when the chapter has no checklist section.
    """
    checklists = []
    for section in sections:
        if section["title"] != CHECKLIST_TITLE:
            continue
        entries: list[list[str]] = []  # the lines of each entry
        for line in section["text"].splitlines():
            if line.startswith(BULLET):
                entries.append([line.removeprefix(BULLET).strip()])
            elif entries:  # a wrapped line of the entry above
                entries[-1].append(line.strip())
            # Lines before the first bullet are not entries.
        checklists.append(
            Checklist(
                id=f"checklist:{chapter}",
                section_id=section["id"],
                entries=[" ".join(lines) for lines in entries],
            )
        )
    return checklists


def extract_questions(chapter: str, sections: list[Section]) -> list[DiscussionQuestion]:
    """Every discussion question as its own item, numbered as in the chapter.

    A line starts a new question only if it carries the next number in
    order, so a wrapped line that happens to start "2010. " stays text.
    """
    questions = []
    for section in sections:
        if section["title"] != QUESTIONS_TITLE:
            continue
        bodies: list[list[str]] = []  # the lines of each question
        for line in section["text"].splitlines():
            start = QUESTION_START.match(line)
            if start and int(start[1]) == len(bodies) + 1:
                bodies.append([start[2].strip()])
            elif bodies:  # a wrapped line of the question above
                bodies[-1].append(line.strip())
        for number, lines in enumerate(bodies, start=1):
            questions.append(
                DiscussionQuestion(
                    id=f"question:{chapter}:{number}",
                    number=number,
                    section_id=section["id"],
                    text=" ".join(lines),
                )
            )
    return questions
