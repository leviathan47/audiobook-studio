"""HTML pages, and the HTML inside EPUB files."""

import re

from bs4 import BeautifulSoup, NavigableString, Tag

from .model import Block, Document
from .text import SCENE_BREAK, decode

HEADINGS = {f"h{n}": n for n in range(1, 7)}
BLOCKS = {"p", "li", "blockquote", "pre", "dt", "dd", "td", "th", "figcaption", "div", "section", "article",
          "header", "footer", "main", "aside", "body", "table", "tr", "ul", "ol", "dl", "figure", "address", "center"}
SKIP = {"script", "style", "template", "noscript", "svg", "head", "iframe", "object", "button", "form", "math"}


def html_blocks(root: Tag, document: Document, anchors: dict[str, str] | None = None,
                where: str = "") -> list[Block]:
    """Walk the page in reading order. `anchors` maps element ids to chapter titles."""
    anchors = anchors or {}
    blocks: list[Block] = []
    buffer: list[str] = []
    pending: list[str] = []  # titles whose anchor was seen but whose text hasn't started

    def add(kind: str, text: str = "", level: int = 0):
        starts = pending.pop(0) if pending and kind != "break" else None
        pending.clear()
        blocks.append(Block(kind, text, level, starts))

    def flush(kind="para", level=0):
        parts = "".join(buffer).split("\n")
        buffer.clear()
        lines = [re.sub(r"\s+", " ", part).strip() for part in parts]
        lines = [line for line in lines if line]
        if not lines:
            return
        if kind == "heading":
            add("heading", " ".join(lines), level)
            return
        for line in lines:
            if SCENE_BREAK.match(line):
                blocks.append(Block("break"))
            else:
                add("para", line)

    def walk(node: Tag, in_heading=False):
        for child in node.children:
            if isinstance(child, NavigableString):
                if type(child) is NavigableString:  # not comments or doctypes
                    buffer.append(re.sub(r"\s+", " ", str(child)))
                continue
            if not isinstance(child, Tag) or child.name in SKIP:
                continue
            anchor = child.get("id") or (child.get("name") if child.name == "a" else None)
            if anchor in anchors:
                if not in_heading and child.name not in ("a", "span"):
                    flush()
                pending.append(anchors[anchor])
            if child.name == "nav":
                text = child.get_text(" ", strip=True)
                if text:
                    document.remove(text[:2000], "Navigation menu", where)
            elif child.name == "sup" and child.find("a") or child.name == "a" and re.fullmatch(
                    r"\[?\(?(\d{1,3}|[*†‡])\)?\]?", child.get_text(strip=True)) and child.get("href", "").find("#") >= 0:
                document.remove(child.get_text(strip=True), "Footnote number", where)
            elif child.name == "br":
                buffer.append(" " if in_heading else "\n")
            elif child.name == "hr":
                flush()
                blocks.append(Block("break"))
            elif child.name == "img":
                if child.get("alt", "").strip():
                    document.remove(child["alt"].strip(), "Picture description", where)
            elif child.name in HEADINGS:
                flush()
                walk(child, True)
                flush("heading", HEADINGS[child.name])
            elif child.name in BLOCKS and not in_heading:
                flush()
                walk(child)
                flush()
            else:
                walk(child, in_heading)

    walk(root)
    flush()
    return blocks


def read_html(data: bytes) -> Document:
    declared = re.search(rb"charset=[\"']?([\w-]+)", data[:4000], re.I)
    soup = None
    if declared and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            encoding = declared.group(1).decode("ascii").lower()
            soup = BeautifulSoup(data.decode(encoding), "html.parser")
        except (LookupError, UnicodeDecodeError):
            soup = None
    document = Document("HTML")
    if soup is None:
        text, encoding, warning = decode(data)
        soup = BeautifulSoup(text, "html.parser")
        if warning:
            document.warnings.append(warning)
    document.encoding = encoding
    if soup.title:
        document.title = soup.title.get_text(" ", strip=True)[:200]
    author = soup.find("meta", attrs={"name": re.compile("^(author|dc.creator)$", re.I)})
    if author:
        document.author = (author.get("content") or "")[:200]
    if soup.html:
        document.language = soup.html.get("lang") or ""
    document.blocks = html_blocks(soup.body or soup, document)
    return document
