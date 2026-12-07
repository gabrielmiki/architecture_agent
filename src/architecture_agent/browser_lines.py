"""The header and footer lines the browser printed on every page of a PDF."""

import re

# For example:
#   "12/1/26, 10:55 AM 2. A Tour of Some Module Styles | Documenting ..."
#   "https://learning.oreilly.com/library/view/.../ch02.html 6/73"
# In the page layout the footer's page counter is three runs, so it can
# also read "6 / 73".
BROWSER_LINE = re.compile(
    r"^\d{1,2}/\d{1,2}/\d{2}, \d{1,2}:\d{2} [AP]M "  # header: date, time, title
    r"|^https?://\S+ \d+ ?/ ?\d+$"  # footer: url, page n/total
)


def is_browser_line(line: str) -> bool:
    return BROWSER_LINE.match(line) is not None
