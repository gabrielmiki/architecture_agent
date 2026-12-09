"""The header and footer lines the browser printed on every page of a PDF."""

import re

from architecture_agent.model import Page

# For example:
#   "12/1/26, 10:55 AM 2. A Tour of Some Module Styles | Documenting ..."
#   "https://learning.oreilly.com/library/view/.../ch02.html 6/73"
# In the page layout the footer's page counter is three runs, so it can
# also read "6 / 73".
HEADER_START = r"^\d{1,2}/\d{1,2}/\d{2}, \d{1,2}:\d{2} [AP]M "  # date and time
BROWSER_LINE = re.compile(
    HEADER_START  # header: date, time, title
    + r"|^https?://\S+ \d+ ?/ ?\d+$"  # footer: url, page n/total
)


def is_browser_line(line: str) -> bool:
    return BROWSER_LINE.match(line) is not None


# The header's title: "Part I. A Collection of Software Architecture Styles".
HEADER_TITLE = re.compile(HEADER_START + r"(.+?) \| ")


def header_title(pages: list[Page]) -> str | None:
    """The chapter title as the browser header prints it, on one line.

    Needs the raw pages: cleaning drops the header.
    """
    for page in pages:
        for line in page["text"].splitlines():
            if match := HEADER_TITLE.match(line):
                return match[1]
    return None
