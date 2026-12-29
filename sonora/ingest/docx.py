"""Word documents."""

import io
import re

from docx import Document as open_docx
from docx.table import Table

from .model import Block, Document
from .text import SCENE_BREAK


def read_docx(data: bytes) -> Document:
    source = open_docx(io.BytesIO(data))
    properties = source.core_properties
    document = Document("DOCX", title=(properties.title or "")[:200], author=(properties.author or "")[:200],
                        language=properties.language or "", encoding="utf-8")
    if document.author.lower() in {"python-docx", "microsoft office user", "user"}:
        document.author = ""
    if document.title.lower() in {"word document", "document"}:
        document.title = ""

    for item in source.iter_inner_content():
        if isinstance(item, Table):
            for row in item.rows:
                cells = list(dict.fromkeys(cell.text.strip() for cell in row.cells if cell.text.strip()))
                if cells:
                    document.blocks.append(Block("para", ", ".join(cells)))
            continue
        text = item.text.strip()
        style = (item.style.name if item.style else "") or ""
        if not text:
            continue
        if SCENE_BREAK.match(text):
            document.blocks.append(Block("break"))
        elif style.lower().startswith("toc"):
            document.remove(text, "Contents page")
        elif match := re.match(r"heading (\d)", style, re.I):
            document.blocks.append(Block("heading", " ".join(text.split()), int(match.group(1))))
        elif style.lower() == "title":
            document.title = document.title or text[:200]
            document.blocks.append(Block("para", text))
        else:
            for line in text.split("\n"):
                if line.strip():
                    document.blocks.append(Block("para", " ".join(line.split())))

    for section in source.sections:
        for part, reason in ((section.header, "Page header"), (section.footer, "Page footer")):
            text = "\n".join(p.text for p in part.paragraphs if p.text.strip())
            if text and not any(entry["text"] == text for entry in document.removed):
                document.remove(text, reason)
    notes = [rel for rel in source.part.rels.values() if rel.reltype.endswith(("/footnotes", "/endnotes"))]
    if any(re.search(rb"<w:(foot|end)note [^>]*w:id=\"[1-9]", rel.target_part.blob) for rel in notes):
        document.warnings.append("This document has footnotes or endnotes. They are not part of the narration.")
    return document
