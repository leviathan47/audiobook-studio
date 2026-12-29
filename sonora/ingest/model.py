"""What every reader produces, whatever the file format."""

from dataclasses import dataclass, field


@dataclass
class Block:
    """One heading, paragraph or scene break, in reading order."""

    kind: str  # "heading", "para" or "break"
    text: str = ""
    level: int = 0
    starts: str | None = None  # title, when the file's own contents list says a chapter starts here


@dataclass
class Document:
    format: str
    blocks: list[Block] = field(default_factory=list)
    title: str = ""
    author: str = ""
    language: str = ""
    encoding: str = ""
    pages: int = 0
    warnings: list[str] = field(default_factory=list)
    # PDF pages that are pictures and haven't been read.
    scanned: list[int] = field(default_factory=list)
    cover: bytes = b""  # the picture on the front of the book, if the file has one
    # Everything the reader left out of the manuscript, so nothing disappears silently.
    removed: list[dict] = field(default_factory=list)

    def remove(self, text: str, reason: str, where: str = "") -> None:
        self.removed.append({"text": text, "reason": reason, "where": where})
