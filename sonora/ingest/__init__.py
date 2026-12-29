"""Book import: validate an uploaded file and turn it into ordered blocks of text."""

import io
import zipfile
from pathlib import Path

from ..errors import SonoraError
from .model import Block, Document

FORMATS = {".pdf": "PDF", ".epub": "EPUB", ".txt": "TXT", ".docx": "DOCX", ".html": "HTML", ".htm": "HTML"}


def _check_zip(data: bytes, label: str, max_unpacked: int) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile:
        raise SonoraError(f"This {label} file is damaged, or isn't really a {label} file.") from None
    if sum(entry.file_size for entry in entries) > max_unpacked or len(entries) > 20_000:
        raise SonoraError(f"This {label} file unpacks to more data than Sonora will open.")
    if any(entry.flag_bits & 1 for entry in entries):
        raise SonoraError(f"This {label} file is password protected. Remove the password and import it again.")


def read_book(filename: str, data: bytes, max_unpacked: int = 800 * 1024 * 1024,
              ocr: dict[int, list] | None = None) -> Document:
    """`ocr` holds the lines recognised on scanned PDF pages, by page number."""
    suffix = Path(filename).suffix.lower()
    label = FORMATS.get(suffix)
    if label is None:
        raise SonoraError("Sonora can open PDF, EPUB, DOCX, TXT and HTML files. This file is none of those.")
    if not data.strip():
        raise SonoraError("This file is empty.")

    if label == "PDF":
        if b"%PDF-" not in data[:1024]:
            raise SonoraError("This file is named .pdf but isn't a PDF.")
        from .pdf import read_pdf as reader
    elif label == "EPUB":
        _check_zip(data, label, max_unpacked)
        from .epub import read_epub as reader
    elif label == "DOCX":
        _check_zip(data, label, max_unpacked)
        from .docx import read_docx as reader
    elif label == "HTML":
        from .html import read_html as reader
    else:
        from .text import read_text as reader

    try:
        document = reader(data, ocr) if label == "PDF" else reader(data)
    except SonoraError:
        raise
    except Exception as error:
        raise SonoraError(f"This {label} file is damaged or uses something Sonora can't read.") from error

    document.format = label
    if not document.scanned and not any(block.text.strip() for block in document.blocks):
        raise SonoraError("No readable text was found in this file.")
    return document


__all__ = ["Block", "Document", "FORMATS", "read_book"]
