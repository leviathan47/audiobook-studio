"""PDF files: rebuild paragraphs from positioned lines and drop running headers and footers."""

import re
from collections import Counter

import pymupdf

from ..errors import SonoraError
from ..manuscript.headings import is_heading_line
from .model import Block, Document
from .text import SCENE_BREAK

PAGE_NUMBER = re.compile(r"^[\s\-–—|\[(]*(?:page\s+)?(\d{1,4}|[ivxlc]{1,7})(?:\s*(?:of|/)\s*\d+)?[\s\-–—|\])]*$", re.I)

BARE_NUMBER = re.compile(r"^(\d{1,3}|(?=[IVXLC])(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))\.?$")
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _lines(page) -> list[dict]:
    lines = []
    for number, block in enumerate(page.get_text("dict")["blocks"]):
        for line in block.get("lines", ()):
            spans = [span for span in line["spans"] if span["text"].strip()]
            text = " ".join("".join(span["text"] for span in line["spans"]).split())
            if not text:
                continue
            x0, y0, x1, y1 = line["bbox"]
            # Justified text can arrive as several pieces on one baseline.
            last = lines[-1] if lines else None
            if last and last["block"] == number and abs(last["y0"] - y0) < 2 and x0 >= last["x1"] - 1:
                last["text"] += " " + text
                last["x1"] = x1
                continue
            lines.append({"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "block": number,
                          "size": round(max(span["size"] for span in spans), 1)})
    return lines


def _margin(page: dict, line: dict) -> str | None:
    if line["y1"] < page["height"] * 0.12:
        return "header"
    return "footer" if line["y0"] > page["height"] * 0.88 else None


def _value(text: str) -> int | None:
    """The number a line consists of, such as "7", "7." or "VII"."""
    match = BARE_NUMBER.match(text)
    if not match:
        return None
    if match.group(1).isdigit():
        return int(match.group(1))
    roman = match.group(1).upper()
    total = sum(-ROMAN[a] if ROMAN[a] < ROMAN.get(b, 0) else ROMAN[a] for a, b in zip(roman, roman[1:] + " "))
    return total


def _mark_numbered_chapters(pages: list[dict]) -> None:
    """Find chapters headed only by a number: 1, 2, 3 and so on, on lines of their own and on later and later pages.

    Page numbers look the same, but they rise by one on every page, so those are recognised first.
    """
    numbers = [(page, line, value) for page in pages for line in page["lines"]
               if (value := _value(line["text"])) is not None]
    steps = Counter((_margin(page, line), page["number"] - value) for page, line, value in numbers
                    if _margin(page, line))
    page_numbers = {step for step, count in steps.items() if count >= max(3, len(pages) * 0.3)}
    chain, last_page = [], 0
    for page, line, value in numbers:
        if (_margin(page, line), page["number"] - value) in page_numbers:
            continue
        if value == len(chain) + 1 and page["number"] > last_page:
            chain.append(line)
            last_page = page["number"]
    if len(chain) >= 3:
        for line in chain:
            line["numbered"] = True
            line["text"] = str(_value(line["text"]))  # "IV." would be read aloud as letters


def _strip_margins(pages: list[dict], document: Document) -> None:
    """Remove lines that repeat at the top or bottom of many pages, and page numbers."""
    def key(line):
        return re.sub(r"\d+", "#", line["text"].lower())

    counts = Counter()
    for page in pages:
        counts.update({(_margin(page, line), key(line)) for line in page["lines"] if _margin(page, line)})
    needed = max(3, len(pages) * 0.2)
    removed: dict[tuple[str, str], list] = {}
    for page in pages:
        kept = []
        for line in page["lines"]:
            place = None if line.get("numbered") else _margin(page, line)
            if place and len(pages) > 1 and PAGE_NUMBER.match(line["text"]):
                removed.setdefault(("Page number", "Page numbers"), []).append(page["number"])
            elif place and counts[(place, key(line))] >= needed and not is_heading_line(line["text"]):
                removed.setdefault((f"Repeated page {place}", line["text"]), []).append(page["number"])
            else:
                kept.append(line)
        page["lines"] = kept
    for (reason, text), numbers in removed.items():
        where = f"page {numbers[0]}" if len(numbers) == 1 else f"{len(numbers)} pages, from page {numbers[0]}"
        document.remove(text, reason, where)


def _join(first: str, second: str) -> str:
    if re.search(r"[a-z]-$", first) and second[:1].islower():
        return first[:-1] + second
    return f"{first} {second}"


def read_pdf(data: bytes) -> Document:
    with pymupdf.open(stream=data, filetype="pdf") as source:
        if source.needs_pass:
            raise SonoraError("This PDF is password protected. Save a copy without the password and import that.")
        document = Document("PDF", pages=len(source), title=(source.metadata.get("title") or "")[:200],
                            author=(source.metadata.get("author") or "")[:200])
        pages, scanned = [], []
        for number, page in enumerate(source, start=1):
            lines = _lines(page)
            if not lines and page.get_images():
                scanned.append(number)
            pages.append({"number": number, "height": page.rect.height, "lines": lines})
        contents = [(title.strip(), page) for level, title, page in source.get_toc() if level <= 2 and title.strip()]

    if scanned and len(scanned) >= len(pages) * 0.8:
        raise SonoraError("This PDF is made of scanned pictures, so it has no text to read. "
                          "Run it through a text recognition (OCR) tool first, then import the result.")
    if scanned:
        listed = ", ".join(map(str, scanned[:12])) + (" and more" if len(scanned) > 12 else "")
        document.warnings.append(f"These pages are pictures with no readable text, so they are missing: {listed}.")

    _mark_numbered_chapters(pages)
    _strip_margins(pages, document)

    sizes = Counter()
    for page in pages:
        for line in page["lines"]:
            sizes[line["size"]] += len(line["text"])
    body = sizes.most_common(1)[0][0] if sizes else 0
    large = sorted({size for size in sizes if size > body * 1.15}, reverse=True)

    starts: dict[int, list[str]] = {}
    for title, page in contents:
        starts.setdefault(page, []).append(title)

    blocks = document.blocks
    for page in pages:
        wanted = starts.get(page["number"], [])
        left = min((line["x0"] for line in page["lines"]), default=0)
        previous, first_on_page = None, True
        page_first = len(blocks)
        for line in page["lines"]:
            text = line["text"]
            if SCENE_BREAK.match(text):
                blocks.append(Block("break"))
                previous = None
                continue
            is_large = line["size"] in large and len(text) < 120
            if is_large or line.get("numbered") or is_heading_line(text):
                level = large.index(line["size"]) + 1 if is_large else 1
                same = previous and previous["heading"] and previous["size"] == line["size"] \
                    and line["y0"] - previous["y1"] < line["size"] and not is_heading_line(text)
                if same:
                    blocks[-1].text += " " + text
                else:
                    blocks.append(Block("heading", text, level))
                previous = {**line, "heading": True}
                first_on_page = False
                continue
            last = blocks[-1] if blocks and blocks[-1].kind == "para" else None
            ended = bool(last) and re.search(r"[.!?:…][\"'”’)\]]*$", last.text) is not None
            if last is None or (previous and previous["heading"]):
                joins = False
            elif first_on_page:
                joins = not ended
            else:
                gap = line["y0"] - previous["y1"]
                indented = line["x0"] - previous["x0"] > 6 and line["x0"] - left > 6
                joins = gap < line["size"] * 0.7 and not (ended and (indented or line["block"] != previous["block"]))
            if joins:
                last.text = _join(last.text, text)
            else:
                blocks.append(Block("para", text))
            previous = {**line, "heading": False}
            first_on_page = False

        # Attach the PDF's own bookmarks to the matching line, or to the top of the page.
        fresh = [block for block in blocks[page_first:] if block.text]
        for title in wanted:
            wanted_key = re.sub(r"\W+", "", title.lower())
            match = next((b for b in fresh if b.starts is None and wanted_key
                          and re.sub(r"\W+", "", b.text.lower()).startswith(wanted_key)), None)
            if match is None and len(wanted) == 1 and fresh:
                match = fresh[0]
            if match is not None and match.starts is None:
                match.starts = title
    return document
