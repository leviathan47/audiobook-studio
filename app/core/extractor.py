import re
from pathlib import Path

import fitz
from ebooklib import epub, ITEM_DOCUMENT
from bs4 import BeautifulSoup


CHAPTER_HEADING = re.compile(
    r"(?im)^\s*((?:chapter|part|book|section)\s+"
    r"(?:\d+|[ivxlcdm]+|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|"
    r"nineteen|twenty)(?:\s*[:.\-–—]\s*.*)?)\s*$"
)


def _clean_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_by_headings(text):
    """Split text at recognizable chapter/part headings; fallback to one chapter."""
    matches = list(CHAPTER_HEADING.finditer(text))
    if not matches:
        cleaned = _clean_text(text)
        return [{"title": "Full Book", "text": cleaned}] if cleaned else []

    chapters = []
    if text[:matches[0].start()].strip():
        chapters.append({
            "title": "Introduction",
            "text": _clean_text(text[:matches[0].start()])
        })

    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = _clean_text(text[match.start():end])
        if body:
            first_line = body.splitlines()[0].strip()
            chapters.append({"title": first_line[:100], "text": body})

    return chapters or []


def extract_chapters(uploaded_file):
    """Return ordered chapter dictionaries: {title, text}."""
    filename = uploaded_file.name.lower()

    if filename.endswith(".txt"):
        text = uploaded_file.read().decode("utf-8", errors="replace")
        return _split_by_headings(text)

    if filename.endswith(".pdf"):
        document = fitz.open(stream=uploaded_file.read(), filetype="pdf")
        try:
            # Keep page boundaries so headings at the top of pages remain detectable.
            text = "\n\n".join(page.get_text("text") for page in document)
        finally:
            document.close()
        return _split_by_headings(text)

    if filename.endswith(".epub"):
        book = epub.read_epub(uploaded_file)
        chapters = []

        # EPUB document items are returned in the book's reading order in common
        # EPUB exports. Skip empty navigation/boilerplate documents.
        for item in book.get_items():
            if item.get_type() != ITEM_DOCUMENT:
                continue

            soup = BeautifulSoup(item.get_content(), "html.parser")
            for tag in soup(["script", "style", "nav"]):
                tag.decompose()

            text = _clean_text(soup.get_text(separator="\n"))
            if not text:
                continue

            heading = soup.find(["h1", "h2", "h3"])
            title = heading.get_text(" ", strip=True) if heading else ""
            if not title:
                title = f"Chapter {len(chapters) + 1}"

            chapters.append({"title": title[:100], "text": text})

        return chapters

    raise ValueError("Unsupported file format")


def extract_text(uploaded_file):
    """Backward-compatible plain-text extraction function."""
    chapters = extract_chapters(uploaded_file)
    return "\n\n".join(chapter["text"] for chapter in chapters)
