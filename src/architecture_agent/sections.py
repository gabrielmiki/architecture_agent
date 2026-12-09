"""Step 3: the chapter's section tree, rebuilt from the book's numbered headings.

The chapter itself is the root section ("section:2"). Its text is the
chapter introduction: everything before the first numbered heading.
"""

import re

from architecture_agent.model import Page, Section, section_id


# A line that may be a heading: "2.4.1 Overview", "P.3 Some Title", "I.2 Examples".
# The number has at least two parts and no dot after it ("2.24. A package"
# is a figure caption); the title starts with a capital letter ("2.34 shows
# an example" is a wrapped figure reference).
HEADING = re.compile(r"^(\w+(?:\.\d+)+) ([A-Z].*)$")

# A title never ends in one of these words, so a heading that does has
# wrapped: "I.2 Style Guides: ... for Explaining a" / "Style".
UNFINISHED_ENDINGS = {"a", "an", "and", "for", "in", "of", "on", "or", "the", "to", "with"}


def is_unfinished(title: str) -> bool:
    return title.split()[-1] in UNFINISHED_ENDINGS


def next_numbers(number: str) -> set[str]:
    """The numbers a heading may have if it follows heading `number`.

    After 2.1.3 comes its first subsection (2.1.3.1), its next sibling (2.1.4)
    or the next sibling of an ancestor (2.2). Never the chapter's next number.
    """
    parts = number.split(".")
    allowed = {f"{number}.1"}
    for depth in range(2, len(parts) + 1):
        *prefix, last = parts[:depth]
        allowed.add(".".join([*prefix, str(int(last) + 1)]))
    return allowed


def in_introduction(sections: list[Section], bodies: list[list[str]]) -> bool:
    """True while no heading and no text has been seen: the chapter title's place."""
    return len(sections) == 1 and not bodies[0]


def heading_wraps(sections: list[Section], bodies: list[list[str]]) -> bool:
    """True right after a heading whose title is unfinished: the line ends it."""
    return len(sections) > 1 and not bodies[-1] and is_unfinished(sections[-1]["title"])


def continues_title(title: str, line: str, whole_title: str | None) -> bool:
    """True if the line is the next piece of a title that wrapped on the page.
    Compared with a space after both, so only whole words match."""
    return whole_title is not None and f"{whole_title} ".startswith(f"{title} {line} ")


def build_sections(
    chapter_number: str, title_prefix: str, pages: list[Page], header_title: str | None = None
) -> list[Section]:
    """`title_prefix` starts the chapter's title line: "2. " or "Part I. ".
    `header_title` is that line as the browser header prints it, whole:
    "Part I. A Collection of Software Architecture Styles". The page may wrap it."""
    title_line = re.compile(rf"^{re.escape(title_prefix)}(.+)$")
    whole_title = header_title.removeprefix(title_prefix) if header_title else None
    root = Section(
        id=section_id(chapter_number),
        number=chapter_number,
        title="Introduction",  # replaced by the chapter title line, if found
        parent_id=None,
        text="",
    )
    sections = [root]
    bodies: list[list[str]] = [[]]  # the text lines of each section

    lines = [line for page in pages for line in page["text"].splitlines()]
    for line in lines:
        heading = HEADING.match(line)
        if heading and heading[1] in next_numbers(sections[-1]["number"]):
            number, title = heading.groups()
            parent = number.rsplit(".", 1)[0]
            sections.append(
                Section(
                    id=section_id(number),
                    number=number,
                    title=title,
                    parent_id=section_id(parent),
                    text="",
                )
            )
            bodies.append([])
        elif heading_wraps(sections, bodies):
            sections[-1]["title"] += " " + line
        elif in_introduction(sections, bodies) and (match := title_line.match(line)):
            root["title"] = match[1]
        elif in_introduction(sections, bodies) and continues_title(root["title"], line, whole_title):
            root["title"] += " " + line
        else:
            bodies[-1].append(line)

    for section, body in zip(sections, bodies):
        section["text"] = "\n".join(body).strip()
    return sections


def heading_lookalikes(section: Section) -> list[str]:
    """Lines of a section's text that look like headings but broke the numbering.

    Usually a wrapped cross-reference ("see Section / 2.1 Hedge Style ..."),
    but it can also be a real heading whose predecessor extraction lost.
    """
    return [line for line in section["text"].splitlines() if HEADING.match(line)]
