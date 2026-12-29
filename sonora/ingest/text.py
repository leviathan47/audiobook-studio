"""Plain text files."""

import re

from ..manuscript.headings import is_heading_line
from .model import Block, Document

SCENE_BREAK = re.compile(r"^[\s*#~•·.\-–—_=⁂]{1,40}$")


def decode(data: bytes) -> tuple[str, str, str | None]:
    """Return (text, encoding, warning)."""
    for bom, name in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(bom):
            return data.decode(name, errors="replace"), name.replace("-sig", ""), None
    try:
        text = data.decode("utf-8")
        if text.count("\x00") <= len(text) * 0.05:
            return text, "utf-8", None
    except UnicodeDecodeError:
        pass
    sample = data[:4000]
    if sample.count(0) > len(sample) * 0.2:
        name = "utf-16-le" if sample[1::2].count(0) >= sample[::2].count(0) else "utf-16-be"
        return data.decode(name, errors="replace"), name, None
    text = data.decode("cp1252", errors="replace")
    return text, "windows-1252", (
        "This file doesn't say how its characters are stored, so Sonora read it as Western European text. "
        "Check accented letters and quotation marks."
    )


def _paragraphs(chunk: list[str]) -> list[str]:
    """Join hard-wrapped lines, but keep verse, lists and one-line paragraphs apart."""
    if len(chunk) < 2:
        return chunk
    longest = max(len(line) for line in chunk)
    body = chunk[:-1]
    wrapped = longest <= 100 and sum(len(line) for line in body) / len(body) > max(40, longest * 0.7)
    if wrapped:
        return [" ".join(chunk)]
    result = [chunk[0]]
    for line in chunk[1:]:
        if line[:1].islower() and result[-1][-1:] not in ".!?\"”":
            result[-1] += " " + line
        else:
            result.append(line)
    return result


def text_blocks(text: str) -> list[Block]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x0c", "\n\n").replace("\x00", "")
    blocks: list[Block] = []
    for raw in re.split(r"\n[ \t]*\n", text):
        pending: list[str] = []

        def flush():
            blocks.extend(Block("para", paragraph) for paragraph in _paragraphs(pending))
            pending.clear()

        for line in (line.strip() for line in raw.split("\n")):
            if not line:
                continue
            if SCENE_BREAK.match(line):
                flush()
                blocks.append(Block("break"))
            elif not pending and is_heading_line(line):
                blocks.append(Block("heading", line, 1))
            else:
                pending.append(line)
        flush()
    return blocks


def read_text(data: bytes) -> Document:
    text, encoding, warning = decode(data)
    document = Document("TXT", encoding=encoding)
    for name in ("title", "author", "language"):
        match = re.search(rf"(?mi)^{name}:[ \t]*(\S.*)$", text[:3000])
        if match:
            setattr(document, name, match.group(1).strip()[:200])
            document.remove(match.group(0).strip(), "Book details, used to fill in the project")
            text = text[:match.start()] + text[match.end():]
    document.blocks = text_blocks(text)
    if warning:
        document.warnings.append(warning)
    if "\ufffd" in text:
        document.warnings.append("Some characters could not be read and show as \ufffd. Search for them before narrating.")
    return document
