"""EPUB books, read in spine order and split where the book's own contents list says."""

import io
import posixpath
import warnings
from urllib.parse import unquote

from bs4 import BeautifulSoup
from ebooklib import ITEM_COVER, ITEM_DOCUMENT, ITEM_IMAGE, epub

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


def _cover(book) -> bytes:
    pictures = {item.get_id(): item for item in book.get_items() if item.get_type() in (ITEM_IMAGE, ITEM_COVER)}
    named = [attributes.get("content") for _, attributes in book.get_metadata("OPF", "cover") if attributes]
    marked = [key for key, item in pictures.items() if "cover-image" in (getattr(item, "properties", None) or [])
              or item.get_type() == ITEM_COVER]
    guessed = [key for key, item in pictures.items() if "cover" in posixpath.basename(item.get_name()).lower()]
    return next((pictures[key].get_content() for key in (*marked, *named, *guessed) if key in pictures), b"")


def read_epub(data: bytes) -> Document:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        book = epub.read_epub(io.BytesIO(data))

    document = Document("EPUB", title=_metadata(book, "title"), author=_metadata(book, "creator"),
                        language=_metadata(book, "language"), encoding="utf-8", cover=_cover(book))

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
