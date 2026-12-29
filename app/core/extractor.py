"""The original extraction functions, now backed by sonora.ingest and sonora.manuscript."""

from pathlib import Path

from sonora.errors import SonoraError
from sonora.ingest import read_book
from sonora.manuscript.chapters import build_chapters


def extract_chapters(uploaded_file) -> list[dict[str, str]]:
    """Extract an ordered list of {title, text} chapters from any supported book file."""
    data = uploaded_file.read()
    if isinstance(data, str):
        data = data.encode("utf-8")
    if not data.strip():
        return []
    try:
        document = read_book(Path(getattr(uploaded_file, "name", "") or "").name, data)
    except SonoraError as error:
        raise ValueError(error.message) from error
    if document.scanned and not document.blocks:
        raise ValueError(document.warnings[0])
    chapters, _ = build_chapters(document)
    return [{"title": c.title, "text": c.text if c.title in ("Introduction", "Full Book")
             else f"{c.title}\n\n{c.text}".strip()} for c in chapters]


def extract_text(uploaded_file) -> str:
    """Backward-compatible plain-text extraction function."""
    return "\n\n".join(chapter["text"] for chapter in extract_chapters(uploaded_file))
