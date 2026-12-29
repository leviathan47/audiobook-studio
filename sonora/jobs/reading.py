"""The reading job: turn the pictures in a scanned PDF into text and chapters."""

import shutil

from ..errors import Conflict
from ..ingest import read_book
from ..ingest.ocr import LANGUAGES, fetch_language, read_pages
from ..manuscript.chapters import build_chapters
from ..storage import Storage
from .manager import JobContext


def require_untouched(storage: Storage, project_id: str) -> None:
    """Reading replaces the chapters, so it must never run over someone's work."""
    if any(c["render"] or c["text"] != c["original_text"] or c["title"] != c["original_title"]
           for c in storage.chapters(project_id)):
        raise Conflict("You've already edited or narrated this book, and reading its scanned pages would replace "
                       "that. Import the file again to make a separate copy, and read that one.")


def make_read(storage: Storage):
    def read(context: JobContext) -> str:
        project = storage.project(context.project_id)
        language = LANGUAGES[context.params["language"]]
        require_untouched(storage, project["id"])
        folder = storage.config.project_dir(project["id"]) / "source"
        source = folder / "original.pdf"
        data = source.read_bytes()
        numbers = read_book(source.name, data).scanned
        if not numbers:
            return "There were no scanned pages to read"
        context.progress(0, f"Getting ready to read {language['name']}")
        fetch_language(storage.config.ocr_dir, language["id"])
        context.progress(0, f"Reading {len(numbers)} scanned pages")
        work = folder / f"pages-{language['id']}"
        pages = read_pages(source, numbers, language["id"], storage.config.ocr_dir, work, context.cancel,
                           lambda done: context.progress(done / len(numbers) * 0.98))
        chapters, report = build_chapters(read_book(source.name, data, ocr=pages))
        context.check()
        require_untouched(storage, project["id"])
        report["read"] = {"pages": len(numbers), "language": language["name"]}
        storage.replace_chapters(project["id"], [vars(c) for c in chapters], report,
                                 project["language"] or language["locale"])
        shutil.rmtree(work, ignore_errors=True)
        return f"Read {len(numbers)} pages and found {len(chapters)} chapter{'s' if len(chapters) != 1 else ''}"
    return read
