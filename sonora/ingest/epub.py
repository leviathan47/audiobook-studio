"""EPUB books, read in spine order and split where the book's own contents list says."""

import io
import posixpath
import warnings
from urllib.parse import unquote

from bs4 import BeautifulSoup
from ebooklib import ITEM_DOCUMENT, epub

from ..errors import SonoraError
from .html import html_blocks
from .model import Block, Document


def _toc_entries(entries, depth=0):
    for entry in entries:
        children = ()
        if isinstance(entry, tuple):
            entry, children = entry[0], entry[1]
        if getattr(entry, "href", None) and getattr(entry, "title", None):
            yield unquote(entry.href), " ".join(entry.title.split()), depth
        yield from _toc_entries(children, depth + 1)


def _metadata(book, name: str) -> str:
    values = book.get_metadata("DC", name)
    return str(values[0][0] or "").strip()[:200] if values else ""


def read_epub(data: bytes) -> Document:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        book = epub.read_epub(io.BytesIO(data))

    document = Document("EPUB", title=_metadata(book, "title"), author=_metadata(book, "creator"),
                        language=_metadata(book, "language"), encoding="utf-8")

    if any(name.endswith("encryption.xml") for name in getattr(book, "_names", [])):
        raise SonoraError("This EPUB is copy protected, so Sonora can't open it.")

    items, seen = [], set()
    for entry in book.spine:
        item_id = entry[0] if isinstance(entry, tuple) else entry
        item = book.get_item_with_id(item_id)
        if item is not None and item.get_type() == ITEM_DOCUMENT and item_id not in seen:
            seen.add(item_id)
            items.append(item)
    if not items:
        items = [item for item in book.get_items() if item.get_type() == ITEM_DOCUMENT]
        document.warnings.append("This EPUB has no reading order, so chapters are in the order the file stores them.")

    # Contents entries point at "file.xhtml" or "file.xhtml#anchor". Ignore deep sub-sections.
    names = {posixpath.basename(item.get_name()) for item in items}
    files: dict[str, str] = {}
    anchors: dict[str, dict[str, str]] = {}
    for href, title, depth in _toc_entries(book.toc):
        path, _, anchor = href.partition("#")
        name = posixpath.basename(path)
        if name not in names or depth > 1:
            continue
        if anchor:
            anchors.setdefault(name, {}).setdefault(anchor, title)
        else:
            files.setdefault(name, title)

    for item in items:
        name = posixpath.basename(item.get_name())
        soup = BeautifulSoup(item.get_content(), "html.parser")
        body = soup.body or soup
        if isinstance(item, epub.EpubNav) or body.find("nav", attrs={"epub:type": "toc"}):
            text = body.get_text("\n", strip=True)
            if text:
                document.remove(text[:4000], "Contents page", name)
            continue
        blocks = html_blocks(body, document, anchors.get(name), name)
        if not blocks:
            continue
        first = next((block for block in blocks if block.text), None)
        if first is not None and first.starts is None and name in files:
            first.starts = files[name]
        document.blocks.extend(blocks)
        document.blocks.append(Block("page"))
    return document
