import re
from pathlib import Path

import fitz
from bs4 import BeautifulSoup
from ebooklib import ITEM_DOCUMENT, epub


CHAPTER_HEADING = re.compile(
    r"(?im)^\s*((?:chapter|part|book|section)\s+"
    r"(?:\d+|[ivxlcdm]+|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|"
    r"nineteen|twenty)(?:\s*[:.\-–—]\s*.*)?)\s*$"
)


def _clean_text(text: str) -> str:
    """Normalize line endings and excessive blank lines without flattening paragraphs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_by_headings(text: str) -> list[dict[str, str]]:
    """Split plain text at recognizable headings; preserve a preface if present."""
    text = _clean_text(text)
    if not text:
        return []

    matches = list(CHAPTER_HEADING.finditer(text))
    if not matches:
        return [{"title": "Full Book", "text": text}]

    chapters = []
    preface = _clean_text(text[:matches[0].start()])
    if preface:
        chapters.append({"title": "Introduction", "text": preface})

    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = _clean_text(text[match.start():end])
        if body:
            title = body.splitlines()[0].strip()
            chapters.append({"title": title[:100], "text": body})

    return chapters


def _read_epub_document(item) -> tuple[str, str]:
    """Return visible text and the best available heading for an EPUB document."""
    soup = BeautifulSoup(item.get_content(), "html.parser")
    for tag in soup(["script", "style", "nav"]):
        tag.decompose()

    heading = soup.find(["h1", "h2", "h3", "h4"])
    title = heading.get_text(" ", strip=True) if heading else ""
    text = _clean_text(soup.get_text(separator="\n"))
    return title, text


def _extract_epub_chapters(uploaded_file) -> list[dict[str, str]]:
    book = epub.read_epub(uploaded_file)
    chapters = []
    seen_ids = set()

    # The EPUB spine defines the intended reading order. get_items() does not
    # guarantee that order, so use spine references and ignore non-document items.
    for entry in book.spine:
        item_id = entry[0] if isinstance(entry, tuple) else entry
        if item_id in seen_ids:
            continue
        seen_ids.add(item_id)

        item = book.get_item_with_id(item_id)
        if item is None or item.get_type() != ITEM_DOCUMENT:
            continue

        title, text = _read_epub_document(item)
        if not text:
            continue

        if not title:
            title = f"Chapter {len(chapters) + 1}"

        chapters.append({"title": title[:100], "text": text})

    # Some malformed/minimal EPUBs have no usable spine. Fall back to document
    # items rather than returning an empty book.
    if not chapters:
        for item in book.get_items():
            if item.get_type() != ITEM_DOCUMENT:
                continue
            title, text = _read_epub_document(item)
            if text:
                chapters.append({
                    "title": (title or f"Chapter {len(chapters) + 1}")[:100],
                    "text": text,
                })

    return chapters


def extract_chapters(uploaded_file) -> list[dict[str, str]]:
    """Extract an ordered list of {title, text} chapters from PDF, EPUB or TXT."""
    filename = Path(getattr(uploaded_file, "name", "") or "").name.lower()
    suffix = Path(filename).suffix

    if suffix == ".txt":
        raw = uploaded_file.read()
        if isinstance(raw, bytes):
            text = raw.decode("utf-8-sig", errors="replace")
        else:
            text = str(raw)
        return _split_by_headings(text)

    if suffix == ".pdf":
        raw = uploaded_file.read()
        try:
            with fitz.open(stream=raw, filetype="pdf") as document:
                text = "\n\n".join(page.get_text("text") for page in document)
        except (fitz.FileDataError, RuntimeError) as error:
            raise ValueError("The PDF is damaged, encrypted, or unreadable.") from error
        return _split_by_headings(text)

    if suffix == ".epub":
        try:
            return _extract_epub_chapters(uploaded_file)
        except Exception as error:
            raise ValueError("The EPUB is damaged or could not be read.") from error

    raise ValueError("Unsupported file format. Use PDF, EPUB or TXT.")


def extract_text(uploaded_file) -> str:
    """Backward-compatible plain-text extraction function."""
    return "\n\n".join(chapter["text"] for chapter in extract_chapters(uploaded_file))
