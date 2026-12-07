"""Step 4: find the chapter's figures and tables, and save their pictures.

Captions are found in the PDF's layout, not in its plain text: a caption
starts with a bold label ("Figure 2.4", "Table 2.1") followed on the same
line by the caption itself. A reference in the text ("Figure 2.4 shows")
is never bold.
"""

import hashlib
import re
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from pypdf import PageObject, PdfReader

from architecture_agent import step_files
from architecture_agent.browser_lines import is_browser_line
from architecture_agent.model import Figure, Section


class FigureError(Exception):
    """The figures cannot be trusted: the step stops rather than guess."""


# The two kinds of captioned picture, and the prefix of their ids and files.
KINDS = {"Figure": "fig", "Table": "table"}


def figure_id(kind: str, number: str) -> str:
    """ "Figure", "2.4" -> "fig:2.4"."""
    return f"{KINDS[kind]}:{number}"


# --- Reading the layout ---------------------------------------------------


class TextRun(NamedTuple):
    """A piece of text written in one font."""

    page: int
    y: float  # height on the page: runs with the same y share a line
    bold: bool
    text: str


class Picture(NamedTuple):
    page: int
    data: bytes  # the image file, ready to save
    extension: str  # ".png", ".jpg"
    width: int  # in pixels
    height: int


def read_page(number: int, page: PageObject) -> list[TextRun | Picture]:
    """The text runs and pictures of one page, in reading order.

    pypdf walks the page and calls our two functions: one for each piece
    of text, one before each drawing command.
    """
    items: list[TextRun | Picture] = []
    images = {name: page.images[name] for name in page.images.keys()}

    def on_text(text, cm, tm, font, size):
        if text.strip():
            font_name = (font or {}).get("/BaseFont", "")
            items.append(TextRun(number, tm[5], "Bold" in font_name, text.strip()))

    def on_operator(operator, args, cm, tm):
        # "Do" draws an object; we keep it only if it is one of the page's images.
        if operator == b"Do" and args[0] in images:
            image = images[args[0]]
            width, height = image.image.size
            extension = Path(image.name).suffix
            items.append(Picture(number, image.data, extension, width, height))

    page.extract_text(visitor_text=on_text, visitor_operand_before=on_operator)
    return items


def read_layout(pdf_path: Path) -> list[TextRun | Picture]:
    """Every text run and picture of the PDF, in reading order."""
    pages = PdfReader(pdf_path).pages
    items: list[TextRun | Picture] = []
    for number, page in enumerate(pages, start=1):
        items.extend(read_page(number, page))
    return items


def join_runs(runs: list[TextRun]) -> str:
    """The runs' text, with single spaces between words."""
    return " ".join(" ".join(run.text for run in runs).split())


class Line(NamedTuple):
    runs: list[TextRun]

    @property
    def text(self) -> str:
        return join_runs(self.runs)


def group_lines(items: list[TextRun | Picture]) -> list[Line | Picture]:
    """Join the runs that share a page and a height into lines."""
    grouped: list[Line | Picture] = []
    for item in items:
        previous = grouped[-1] if grouped else None
        if (
            isinstance(item, TextRun)
            and isinstance(previous, Line)
            and (previous.runs[0].page, previous.runs[0].y) == (item.page, item.y)
        ):
            previous.runs.append(item)
        elif isinstance(item, TextRun):
            grouped.append(Line([item]))
        else:
            grouped.append(item)
    return grouped


# --- Finding captions and their pictures -------------------------------------

LABEL = re.compile(r"(Figure|Table) (\d+\.\d+)")


class Caption(NamedTuple):
    kind: str  # "Figure" or "Table"
    number: str
    lines: list[str]  # the caption as laid out, without its label
    picture: Picture | None


def caption_label(line: Line) -> re.Match | None:
    """The label if the line starts a caption: a bold "Figure 2.4", then
    text starting with a capital letter or "(" ("(a) The ...")."""
    first, *rest = line.runs
    label = LABEL.fullmatch(first.text) if first.bold else None
    if label and rest and (rest[0].text[0].isupper() or rest[0].text[0] == "("):
        return label
    return None


def real_pictures(items: list[TextRun | Picture]) -> set[bytes]:
    """The data of pictures that can be figures. Margin icons are small and
    repeat on many pages; a figure is drawn once."""
    pictures = [item for item in items if isinstance(item, Picture)]
    hashes = [hashlib.sha1(picture.data).digest() for picture in pictures]
    drawn = Counter(hashes)
    return {
        picture.data
        for picture, picture_hash in zip(pictures, hashes)
        if min(picture.width, picture.height) >= 50 and drawn[picture_hash] == 1
    }


def without_picture(caption: Caption) -> Caption:
    """An unmatched caption keeps only its first line: we cannot tell where
    it ends. A word broken at the end of that line is dropped too, since
    the rest of the word is on the next line."""
    first = caption.lines[0]
    if first.endswith("-"):
        first = first.rsplit(" ", 1)[0]
    return caption._replace(lines=[first])


def find_captions(items: list[TextRun | Picture], headings: set[str]) -> list[Caption]:
    """Pair each caption with the next real picture in reading order.

    The search stops at the next caption or heading: the caption then gets
    no picture.
    """
    real = real_pictures(items)
    captions: list[Caption] = []
    open_caption: Caption | None = None  # waiting for its picture

    for item in group_lines(items):
        if isinstance(item, Picture):
            if open_caption and item.data in real:
                captions.append(open_caption._replace(picture=item))
                open_caption = None
            continue
        if is_browser_line(item.text):
            continue
        label = caption_label(item)
        if open_caption and (label or item.text in headings):
            captions.append(without_picture(open_caption))
            open_caption = None
        if label:
            kind, number = label.groups()
            open_caption = Caption(kind, number, [join_runs(item.runs[1:])], None)
        elif open_caption:
            open_caption.lines.append(item.text)
    if open_caption:
        captions.append(without_picture(open_caption))
    return captions


# --- Captions in the section text --------------------------------------------


def loose_pattern(text: str) -> re.Pattern:
    """Match text whatever its line breaks and hyphens: the section text
    has rejoined the words that the layout splits across lines."""
    chars = [char for char in text if not char.isspace() and char != "-"]
    return re.compile(r"[\s-]*".join(re.escape(char) for char in chars))


def cut_caption(sections: list[Section], caption: Caption) -> tuple[str | None, str]:
    """Cut the caption out of the first section whose text holds it.

    Changes that section's text, and returns the section's id with the
    caption as the section text spells it, on one line. When no section
    holds it (an earlier step file was edited by hand, say), the id is
    None and the caption is given as laid out; the review page lists it.
    """
    label = f"{caption.kind} {caption.number}"
    pattern = loose_pattern(label + " ".join(caption.lines))
    for section in sections:
        if match := pattern.search(section["text"]):
            before = section["text"][: match.start()].rstrip()
            after = section["text"][match.end() :].lstrip()
            section["text"] = "\n".join(part for part in (before, after) if part)
            spelled = " ".join(match.group().split())
            return section["id"], spelled.removeprefix(label).strip()
    return None, " ".join(caption.lines)


# One figure or table number, such as "2.4", but not the "2.1" of a
# section number such as "2.1.3".
NUMBER = r"\d+\.\d+(?!\.\d)"

MENTION = re.compile(
    rf"""
    \b(Figure|Table)s?\s+                     # "Figure", "Figures", "Table", "Tables"
    (
      {NUMBER}                                # the first number: "2.2"
      (?:(?:\s*,\s*|\s+)(?:and\s+)?{NUMBER})* # more: ", 2.3"  " and 2.3"  ", and 2.3"
    )
    """,
    re.VERBOSE,
)


def mentions(sections: list[Section]) -> dict[str, list[str]]:
    """For each figure id, the ids of the sections whose text names it."""
    mentioned: dict[str, list[str]] = {}
    for section in sections:
        for match in MENTION.finditer(section["text"]):
            kind, numbers = match.groups()
            for number in re.findall(NUMBER, numbers):
                ids = mentioned.setdefault(figure_id(kind, number), [])
                if section["id"] not in ids:
                    ids.append(section["id"])
    return mentioned


# --- The step -----------------------------------------------------------------


class FiguresStep(NamedTuple):
    figures: list[Figure]
    sections: list[Section]  # step 3's sections, with the captions cut out
    images: dict[str, bytes]  # file name under the chapter folder -> image file


def image_name(caption: Caption) -> str:
    """ "images/fig_2.4.png" """
    file_name = f"{KINDS[caption.kind]}_{caption.number}{caption.picture.extension}"
    return f"{step_files.IMAGES}/{file_name}"


def extract_figures(pdf_path: Path, sections: list[Section]) -> FiguresStep:
    sections = [dict(section) for section in sections]  # do not edit step 3's
    headings = {f"{s['number']} {s['title']}" for s in sections if s["parent_id"]}

    figures: list[Figure] = []
    images: dict[str, bytes] = {}
    for caption in find_captions(read_layout(pdf_path), headings):
        new_id = figure_id(caption.kind, caption.number)
        if any(figure["id"] == new_id for figure in figures):
            raise FigureError(f"two captions are labelled {caption.kind} {caption.number}")
        home, text = cut_caption(sections, caption)
        image = image_name(caption) if caption.picture else None
        if image:
            images[image] = caption.picture.data
        figures.append(
            {
                "id": new_id,
                "number": caption.number,
                "caption": text,
                "image": image,
                "section_id": home,
                "mentioned_in": [],
            }
        )

    # Mentions are searched after every caption is cut out, so that a
    # caption does not count as a mention of itself.
    mentioned = mentions(sections)
    for figure in figures:
        figure["mentioned_in"] = mentioned.get(figure["id"], [])

    return FiguresStep(figures, sections, images)
