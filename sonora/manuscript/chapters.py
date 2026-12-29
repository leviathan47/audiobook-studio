"""Turning a document's blocks into chapters."""

import re
from collections import Counter
from dataclasses import dataclass

from ..ingest.model import Block, Document
from .clean import clean_text, is_junk
from .headings import (CONTENTS, FRONT, NAMED, is_bare_number, is_heading_line, looks_like_title, strip_leader,
                       title_key)

SCENE = "* * *"
PART_SIZE = 15_000
_GUTENBERG = re.compile(r"\*\*\*\s*(start|end) of (?:the|this) project gutenberg", re.I)


@dataclass
class Chapter:
    title: str
    text: str
    kind: str = "chapter"
    included: bool = True
    note: str = ""


def _body(blocks: list[Block]) -> str:
    parts: list[str] = []
    for block in blocks:
        if block.kind == "break":
            if parts and parts[-1] != SCENE:
                parts.append(SCENE)
        elif block.text:
            parts.append(block.text)
    while parts and parts[-1] == SCENE:
        parts.pop()
    return "\n\n".join(parts)


def _clean(document: Document) -> tuple[list[Block], Counter]:
    counts, blocks = Counter(), []
    for block in document.blocks:
        if block.kind in ("heading", "para"):
            text = clean_text(block.text, counts)
            if not text:
                continue
            if is_junk(text):
                document.remove(text, "Symbols with nothing to read aloud")
                continue
            block = Block(block.kind, text, block.level, block.starts)
        blocks.append(block)
    return blocks, counts


def _gutenberg(blocks: list[Block]) -> tuple[list[Block], list[Block], list[Block]]:
    """Separate Project Gutenberg's licence text, which must not be narrated as part of the book."""
    start = end = None
    for index, block in enumerate(blocks):
        match = _GUTENBERG.search(block.text)
        if match and match.group(1).lower() == "start" and start is None:
            start = index
        elif match and match.group(1).lower() == "end":
            end = index
            break
    before = blocks[: start + 1] if start is not None else []
    after = blocks[end:] if end is not None else []
    return before, blocks[len(before): len(blocks) - len(after)], after


def _boundaries(blocks: list[Block], pdf: bool) -> list[tuple[int, str]]:
    marked = [(i, b.starts) for i, b in enumerate(blocks) if b.starts]
    if len(marked) >= 2:
        return marked

    named = [i for i, b in enumerate(blocks) if b.text and is_heading_line(b.text)]
    headings = [i for i, b in enumerate(blocks) if b.kind == "heading"]
    if pdf and len(named) >= 2:
        chosen = named
    else:
        levels = Counter(blocks[i].level for i in headings)
        repeated = [level for level, count in sorted(levels.items()) if count >= 2]
        limit = repeated[0] if repeated else max(levels, default=0)
        chosen = sorted({i for i in headings if blocks[i].level <= limit} | set(named))
    return [(i, strip_leader(blocks[i].text)) for i in chosen]


def _split_unmarked(blocks: list[Block]) -> list[Chapter]:
    text = _body(blocks)
    if len(text) <= PART_SIZE * 1.4:
        return [Chapter("Full Book", text)]
    parts, current, size = [], [], 0
    for paragraph in text.split("\n\n"):
        if size > PART_SIZE or (paragraph == SCENE and size > PART_SIZE * 0.6):
            parts.append(current)
            current, size = [], 0
            if paragraph == SCENE:
                continue
        current.append(paragraph)
        size += len(paragraph)
    if size < PART_SIZE * 0.3 and parts:
        parts[-1].extend(current)
    elif current:
        parts.append(current)
    return [Chapter(f"Part {n}", "\n\n".join(part)) for n, part in enumerate(parts, start=1)]


def _split(blocks: list[Block], pdf: bool) -> list[Chapter]:
    bounds = _boundaries(blocks, pdf)
    if not bounds:
        return _split_unmarked(blocks)

    chapters: list[Chapter] = []
    preface = _body(blocks[: bounds[0][0]])
    if preface:
        chapters.append(Chapter("Introduction", preface))

    drafts = []
    for number, (index, title) in enumerate(bounds):
        stop = bounds[number + 1][0] if number + 1 < len(bounds) else len(blocks)
        content = blocks[index:stop]
        # The heading becomes the title, so it is not repeated in the text.
        key = title_key(title)
        if content[0].kind == "heading" or title_key(content[0].text) == key or is_heading_line(content[0].text):
            heading = strip_leader(content[0].text)
            content = content[1:]
            if title_key(heading) not in key:
                title = f"{title}: {heading}" if key not in title_key(heading) else heading
        if is_bare_number(title) and content and content[0].text and len(content) > 1 \
                and (content[0].kind == "heading" or looks_like_title(content[0].text)):
            title = f"{title.rstrip(' .:')}: {content[0].text}"
            content = content[1:]
        drafts.append(Chapter(title[:200], _body(content)))

    # A contents page is a run of headings with nothing under them that all appear again later.
    keys = [title_key(d.title) for d in drafts]
    contents: list[Chapter] = []
    for i, draft in enumerate(drafts):
        later = keys[i + 1:]
        repeats = any(keys[i] and (k.startswith(keys[i]) or (len(k) > 5 and keys[i].startswith(k))) for k in later)
        if CONTENTS.match(draft.title) or (repeats and len(draft.text) < 200 and i < len(drafts) / 2):
            contents.append(draft)
            continue
        if contents:
            chapters.append(_contents(contents))
            contents = []
        chapters.append(draft)
    if contents:
        chapters.append(_contents(contents))
    return chapters


def _contents(drafts: list[Chapter]) -> Chapter:
    lines = []
    for draft in drafts:
        if not CONTENTS.match(draft.title):
            lines.append(draft.title)
        if draft.text:
            lines.append(draft.text)
    return Chapter("Contents", "\n\n".join(lines), "contents", False, "Contents page, left out of the narration")


def build_chapters(document: Document) -> tuple[list[Chapter], dict]:
    """Return the chapters and a report of what was changed or left out on the way."""
    blocks, repairs = _clean(document)
    before, middle, after = _gutenberg(blocks)
    middle = [b for b in middle if b.kind != "page"]
    chapters = _split(middle, document.format == "PDF") if any(b.text for b in middle) else []

    bounds = _boundaries(middle, document.format == "PDF")
    for index, chapter in enumerate(chapters):
        # Text before the first heading was given the title "Introduction" by Sonora, not by the book.
        before_first = index == 0 and bool(bounds) and bool(_body(middle[: bounds[0][0]]))
        if chapter.kind == "chapter" and len(chapter.text) < 4000 and FRONT.search(chapter.text) \
                and (before_first or not NAMED.match(chapter.title)) and chapter in chapters[:4]:
            chapter.kind, chapter.included = "front", False
            chapter.note = "Looks like a copyright page, left out of the narration"
    for extra, position in ((before, 0), (after, len(chapters) + (1 if before else 0))):
        text = _body([b for b in extra if b.kind != "page"])
        if text:
            chapters.insert(position, Chapter("Project Gutenberg notice", text, "front", False,
                                              "Licence text, not part of the book"))
    chapters = [c for c in chapters if c.title or c.text]
    if chapters and not any(c.included for c in chapters):
        for chapter in chapters:
            chapter.included = True

    warnings = list(document.warnings)
    if len(chapters) > 1 and chapters[0].title == "Part 1" and chapters[-1].title == f"Part {len(chapters)}":
        warnings.append("No chapter headings were found, so Sonora divided the book into parts of similar length. "
                        "Rename, split or merge them in the editor.")
    report = {
        "format": document.format, "encoding": document.encoding, "pages": document.pages,
        "scanned": len(document.scanned), "warnings": warnings,
        "repairs": [{"what": what, "count": count} for what, count in repairs.items()],
        "removed": _collapse(document.removed),
    }
    return chapters, report


def _collapse(removed: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for entry in removed:
        grouped.setdefault(entry["reason"], []).append(entry)
    result = []
    for reason, entries in grouped.items():
        if reason == "Footnote number":
            result.append({"reason": "Footnote numbers", "where": "", "text": " ".join(e["text"] for e in entries)})
        else:
            result.extend(entries)
    return result
