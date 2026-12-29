from io import BytesIO

import pymupdf as fitz

from app.core.extractor import extract_chapters, extract_text


def named_file(name: str, content: bytes) -> BytesIO:
    file = BytesIO(content)
    file.name = name
    return file


def test_txt_splits_chapters_and_keeps_preface():
    source = (
        "A short introduction.\n\n"
        "Chapter 1: The Beginning\nFirst chapter text.\n\n"
        "Chapter 2: The Journey\nSecond chapter text."
    ).encode("utf-8")

    chapters = extract_chapters(named_file("book.txt", source))

    assert [chapter["title"] for chapter in chapters] == [
        "Introduction",
        "Chapter 1: The Beginning",
        "Chapter 2: The Journey",
    ]
    assert "A short introduction." in chapters[0]["text"]
    assert "Second chapter text." in chapters[2]["text"]


def test_txt_supports_utf8_bom_and_fallback_chapter():
    source = "\ufeffA book without explicit chapter headings.".encode("utf-8")

    chapters = extract_chapters(named_file("book.txt", source))

    assert len(chapters) == 1
    assert chapters[0]["title"] == "Full Book"
    assert chapters[0]["text"] == "A book without explicit chapter headings."


def test_extract_text_remains_backward_compatible():
    source = b"Chapter 1\nHello world."

    text = extract_text(named_file("book.txt", source))

    assert "Chapter 1" in text
    assert "Hello world." in text


def test_pdf_extracts_searchable_text_and_splits_headings():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Chapter 1: Arrival")
    page.insert_text((72, 100), "The story begins.")
    page.insert_text((72, 150), "Chapter 2: Departure")
    page.insert_text((72, 178), "The journey continues.")
    content = document.tobytes()
    document.close()

    chapters = extract_chapters(named_file("book.pdf", content))

    assert len(chapters) == 2
    assert chapters[0]["title"] == "Chapter 1: Arrival"
    assert "The story begins." in chapters[0]["text"]
    assert chapters[1]["title"] == "Chapter 2: Departure"


def test_empty_txt_returns_no_chapters():
    assert extract_chapters(named_file("empty.txt", b" \n\n ")) == []
