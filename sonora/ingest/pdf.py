"""PDF files: rebuild paragraphs from positioned lines and drop running headers and footers."""

import re
from collections import Counter

import pymupdf

from ..errors import SonoraError
from ..manuscript.headings import is_heading_line, looks_like_title
from .model import Block, Document
from .text import SCENE_BREAK

PAGE_NUMBER = re.compile(r"^[\s\-–—|\[(]*(?:page\s+)?(\d{1,4}|[ivxlc]{1,7})(?:\s*(?:of|/)\s*\d+)?[\s\-–—|\])]*$", re.I)

BARE_NUMBER = re.compile(r"^(\d{1,3}|(?=[IVXLC])(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))\.?$")
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


NOTE = re.compile(r"^(?:\d{1,3}|[*†‡§]{1,3})[.)]?\s*[^\W\d_“\"'‘]")
SUPERSCRIPT, BOLD = 1, 16


def _words(spans: list[dict], read: bool) -> tuple[str, list[str]]:
    """The text of a line without its raised footnote numbers, and those numbers."""
    parts, notes = [], []
    for index, span in enumerate(spans):
        text = span["text"]
        if read and index and span["bbox"][0] - spans[index - 1]["bbox"][2] > 0.8:
            parts.append(" ")  # recognition sometimes leaves out the space before a one-letter word
        before = "".join(parts).rstrip()
        if span["flags"] & SUPERSCRIPT and before and not before[-1].isdigit() \
                and re.fullmatch(r"\s*(?:\d{1,3}|[*†‡§]{1,3})\s*", text):
            notes.append(text.strip())
            continue
        parts.append(text)
    return " ".join("".join(parts).split()), notes


def page_lines(page, read=None) -> list[dict]:
    """The lines of a page in reading order. `read` is the result of text recognition, for a scanned page."""
    lines = []
    for number, block in enumerate(page.get_text("dict", textpage=read)["blocks"]):
        for line in block.get("lines", ()):
            spans = [span for span in line["spans"] if span["text"].strip()]
            text, notes = _words(line["spans"], read is not None)
            if not text:
                continue
            x0, y0, x1, y1 = line["bbox"]
            # Justified text can arrive as several pieces on one baseline.
            last = lines[-1] if lines else None
            if last and last["block"] == number and abs(last["y0"] - y0) < 2 and x0 >= last["x1"] - 1:
                last["text"] += " " + text
                last["notes"] += notes
                last["x1"] = x1
                continue
            lines.append({"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "block": number,
                          "notes": notes, "bold": all(span["flags"] & BOLD for span in spans),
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


def _is_picture(page, lines: list[dict], repeated: set[str]) -> bool:
    """A scanned page: a picture, and no text except a stamp that scanning apps add to every page."""
    if any(line["text"] not in repeated for line in lines):
        return False
    if not lines:
        return bool(page.get_images())
    area = abs(page.rect.width * page.rect.height)
    return any(abs(pymupdf.Rect(image["bbox"]) & page.rect) > area * 0.5 for image in page.get_image_info())


def _cover(page) -> bytes:
    """The first page, if it is a picture in colour. A page of text makes a poor cover."""
    area = abs(page.rect.width * page.rect.height)
    if not any(abs(pymupdf.Rect(image["bbox"]) & page.rect) > area * 0.6 for image in page.get_image_info()):
        return b""
    small = page.get_pixmap(matrix=pymupdf.Matrix(64 / page.rect.width, 64 / page.rect.width), alpha=False, colorspace=pymupdf.csRGB)
    dots = small.samples
    vivid = sum(max(dots[i:i + 3]) - min(dots[i:i + 3]) > 40 for i in range(0, len(dots) - 2, 3))
    if vivid < small.width * small.height * 0.15:
        return b""
    scale = 1400 / max(page.rect.width, page.rect.height)
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False, colorspace=pymupdf.csRGB).tobytes("jpeg")


def _fit_sizes(pages: list[dict], body: float) -> float:
    """Recognised text has only rough sizes, so call a line large only when it's clearly taller and reads as a title."""
    read = [line for page in pages if page["read"] for line in page["lines"]]
    heights = sorted(line["y1"] - line["y0"] for line in read)
    usual = heights[len(heights) // 2] if heights else 0
    body = body or round(usual, 1)
    for line in read:
        tall = line["y1"] - line["y0"] > usual * 1.35 and looks_like_title(line["text"])
        line["size"], line["bold"] = (round(body * 1.5, 1) if tall else body), False
    return body


def _strip_notes(pages: list[dict], body: float, document: Document) -> None:
    """Take out footnotes at the foot of a page: small print that starts with a number or a symbol, or lines that
    start with the very numbers raised in the text above them."""
    for page in pages:
        if page["read"]:
            continue
        lines, start = page["lines"], len(page["lines"])
        while start and lines[start - 1]["size"] <= body * 0.92 and lines[start - 1]["y0"] > page["height"] * 0.4:
            start -= 1
        first = next((i for i in range(start, len(lines)) if NOTE.match(lines[i]["text"])), None)
        marks = [note for line in lines for note in line["notes"]]
        if first is None and marks:
            starts = [next((i for i, line in enumerate(lines) if line["y0"] > page["height"] * 0.4
                            and re.match(rf"{re.escape(mark)}[.)]?\s*[^\W\d_]", line["text"])), None) for mark in marks]
            if None not in starts and starts == sorted(set(starts)):
                first = start = starts[0]
        if first is not None and start:  # a page that is all small print isn't footnotes
            document.remove(" ".join(line["text"] for line in lines[first:]), "Footnote", f"page {page['number']}")
            page["lines"] = lines[:first]
        for line in page["lines"]:
            for note in line["notes"]:
                document.remove(note, "Footnote number", f"page {page['number']}")


def _mark_titles(pages: list[dict], body: float) -> bool:
    """Find chapter titles that look like the text around them. Only used when nothing clearer marks the chapters.

    A title is a short line without a full stop that is bold in a book that isn't, or that opens a page after the
    text before it has ended, and stands in the middle or has space under it.
    """
    lines = [line for page in pages for line in page["lines"]]
    bold_book = sum(line["bold"] for line in lines) > len(lines) * 0.3
    ended, found = True, []
    for page in pages:
        for index, line in enumerate(page["lines"]):
            text = line["text"]
            after = page["lines"][index + 1] if index + 1 < len(page["lines"]) else None
            if ended and after and len(text) < 80 and not re.search(r"[.,;:]$", text) and any(map(str.isalpha, text)):
                left = min(other["x0"] for other in page["lines"])
                right = max(other["x1"] for other in page["lines"])
                centred = line["x0"] - left > 20 and abs((line["x0"] - left) - (right - line["x1"])) < 12
                spaced = after["y0"] - line["y1"] > body * 0.9
                if (line["bold"] and not bold_book and not after["bold"]) \
                        or (index == 0 and (centred or spaced) and looks_like_title(text)):
                    found.append(line)
            ended = re.search(r"[.!?:…][\"'”’)\]]*$", text) is not None \
                or SCENE_BREAK.match(text) is not None or (bool(found) and found[-1] is line)
    if len(found) < 3 or len({line["text"] for line in found}) < len(found) * 0.8:
        return False
    for line in found:
        line["title"] = True
    return True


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


def read_pdf(data: bytes, ocr: dict[int, list] | None = None) -> Document:
    """`ocr` holds the lines recognised on scanned pages, by page number."""
    ocr = ocr or {}
    with pymupdf.open(stream=data, filetype="pdf") as source:
        if source.needs_pass:
            raise SonoraError("This PDF is password protected. Save a copy without the password and import that.")
        document = Document("PDF", pages=len(source), title=(source.metadata.get("title") or "")[:200],
                            author=(source.metadata.get("author") or "")[:200])
        found = [page_lines(page) for page in source]
        counts = Counter(text for lines in found for text in {line["text"] for line in lines})
        repeated = {text for text, count in counts.items() if count >= max(3, len(found) * 0.5)}
        document.cover = _cover(source[0]) if len(source) else b""
        pages = []
        for number, (page, lines) in enumerate(zip(source, found), start=1):
            if number not in ocr and _is_picture(page, lines, repeated):
                document.scanned.append(number)
                lines = []
            pages.append({"number": number, "height": page.rect.height, "read": number in ocr,
                          "lines": ocr.get(number, lines)})
        contents = [(title.strip(), page) for level, title, page in source.get_toc() if level <= 2 and title.strip()]

    scanned = document.scanned
    if scanned and len(scanned) >= len(pages) * 0.8:
        document.scanned = [page["number"] for page in pages]
        document.warnings.append("This PDF is made of scanned pictures, so Sonora has to read the pages first.")
        return document
    if scanned:
        listed = ", ".join(map(str, scanned[:12])) + (" and more" if len(scanned) > 12 else "")
        document.warnings.append(f"These pages are scanned pictures, so their text is missing: {listed}.")

    sizes = Counter()
    for page in pages:
        for line in () if page["read"] else page["lines"]:
            sizes[line["size"]] += len(line["text"])
    body = sizes.most_common(1)[0][0] if sizes else 0
    if ocr:
        body = _fit_sizes(pages, body)

    _mark_numbered_chapters(pages)
    _strip_margins(pages, document)
    _strip_notes(pages, body, document)

    remaining = [line for page in pages for line in page["lines"]]
    large = sorted({line["size"] for line in remaining if line["size"] > body * 1.15}, reverse=True)
    clear = sum(line["size"] in large and len(line["text"]) < 120 or bool(line.get("numbered"))
                or is_heading_line(line["text"]) for line in remaining)
    if len(contents) < 2 and clear < 2 and _mark_titles(pages, body):
        document.warnings.append("The chapters weren't clearly marked, so Sonora went by lines that look like titles. "
                                 "Check the chapter list.")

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
            if is_large or line.get("numbered") or line.get("title") or is_heading_line(text):
                level = large.index(line["size"]) + 1 if is_large else 1
                same = previous and previous["heading"] and previous["size"] == line["size"] \
                    and line["y0"] - previous["y1"] < line["size"] and not is_heading_line(text)
                if same:
                    blocks[-1].text += ("" if blocks[-1].text.endswith("-") else " ") + text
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
