"""Projects, chapters and project files such as covers and music."""

import io
import logging
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from PIL import Image
from pydantic import BaseModel, Field

from ..audio import ffmpeg
from ..errors import Conflict, NotFound, SonoraError
from ..ingest import read_book
from ..manuscript.chapters import build_chapters
from ..manuscript.narration import suggest_cast
from ..publishing import artwork
from ..settings import ChapterSettings, Narration, ProjectSettings
from ..storage import Storage, new_id, now
from .views import chapter_summary, project_detail, project_summary

log = logging.getLogger("sonora.api")
router = APIRouter(prefix="/api/projects")

AUDIO_SLOTS = ("intro", "outro", "ambience")


def store(request: Request) -> Storage:
    return request.app.state.storage


async def read_limited(upload: UploadFile, limit: int) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise SonoraError(f"This file is too large. The limit is {limit // 1_048_576} MB.", status=413)
    return data


def readable_title(filename: str) -> str:
    title = " ".join(re.sub(r"[_]+|(?<=\w)-(?=\w)", " ", Path(filename).stem).split())[:200]
    # "my-book.pdf" is a file name, "My book" is a title.
    return title[:1].upper() + title[1:] or "Untitled book"


def voices_in(settings: ProjectSettings) -> set[str]:
    return {settings.narration.voice, *(member.voice for member in settings.cast)}


def require_idle(storage: Storage, project_id: str) -> None:
    if storage.jobs(project_id=project_id, active=True):
        raise Conflict("This book is being worked on. Wait for the job to finish, or cancel it on the Queue page.")


@router.get("")
def list_projects(request: Request, deleted: bool = False):
    storage = store(request)
    return [project_summary(storage, project) for project in storage.projects(deleted=deleted)]


@router.post("", status_code=201)
async def import_book(request: Request, file: UploadFile = File(...), voice: str = Form("")):
    storage, engine = store(request), request.app.state.engine
    name = Path((file.filename or "book").replace("\\", "/")).name
    data = await read_limited(file, storage.config.max_upload_bytes)
    settings = ProjectSettings()
    if voice:
        engine.resolve(voice)
        settings.narration = Narration(voice=voice)

    def work():
        document = read_book(name, data, storage.config.max_unpacked_bytes)
        chapters, report = build_chapters(document)
        if not chapters and not document.scanned:
            raise SonoraError("No readable text was found in this file.")
        project_id = new_id()
        folder = storage.config.project_dir(project_id) / "source"
        folder.mkdir(parents=True)
        settings.painting = artwork.pick_painting([artwork.painting_of(p) for p in storage.projects()])
        if document.cover:
            try:
                settings.assets["cover"] = save_picture(document.cover, folder.parent / "assets", "cover")
            except SonoraError:
                log.info("the book's own cover couldn't be used", extra={"project": project_id})
        (folder / f"original{Path(name).suffix.lower()}").write_bytes(data)
        storage.create_project(project_id=project_id, title=document.title or readable_title(name),
                               author=document.author, language=document.language, source_name=name,
                               settings=settings, report=report, chapters=[vars(c) for c in chapters])
        log.info("book imported", extra={"project": project_id, "format": report["format"],
                                         "chapters": len(chapters), "bytes": len(data)})
        return project_detail(storage, storage.project(project_id))

    return await run_in_threadpool(work)


@router.get("/{project_id}")
def get_project(request: Request, project_id: str):
    storage = store(request)
    return project_detail(storage, storage.project(project_id))


class ProjectPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    author: str | None = Field(None, max_length=200)
    language: str | None = Field(None, max_length=40)
    settings: ProjectSettings | None = None


@router.patch("/{project_id}")
def update_project(request: Request, project_id: str, patch: ProjectPatch):
    storage = store(request)
    project = storage.project(project_id)
    fields = patch.model_dump(exclude_none=True, exclude={"settings"})
    if "title" in fields and not fields["title"].strip():
        raise SonoraError("A book needs a title.")
    if patch.settings:
        engine = request.app.state.engine
        # A voice that has since been removed must not block changes to anything else.
        for voice in voices_in(patch.settings) - voices_in(project["settings"]):
            engine.resolve(voice)
        # Files are only attached through the upload endpoints.
        patch.settings.assets = project["settings"].assets
        fields["settings"] = patch.settings
    if fields:
        storage.update_project(project_id, **fields)
    return project_detail(storage, storage.project(project_id))


@router.delete("/{project_id}", status_code=204)
def delete_project(request: Request, project_id: str, forever: bool = False):
    """The first delete only hides the project. Its files stay until it is deleted forever."""
    storage = store(request)
    if forever:
        storage.purge_project(project_id)
        return
    storage.project(project_id)
    require_idle(storage, project_id)
    storage.update_project(project_id, deleted_at=now())


@router.post("/{project_id}/restore")
def restore_project(request: Request, project_id: str):
    storage = store(request)
    storage.project(project_id, deleted=True)
    storage.update_project(project_id, deleted_at=None)
    return project_summary(storage, storage.project(project_id))


@router.get("/{project_id}/cover")
def get_cover(request: Request, project_id: str, size: int = 480, shape: Literal["square", "book"] = "square"):
    storage = store(request)
    project = storage.project(project_id, deleted=None)
    output = io.BytesIO()
    draw = artwork.book_image if shape == "book" else artwork.cover_image
    draw(project, storage.config.project_dir(project_id), max(64, min(size, 1600))).save(output, "JPEG", quality=88)
    return Response(output.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=31536000"})


@router.get("/{project_id}/cast-suggestions")
def cast_suggestions(request: Request, project_id: str):
    storage = store(request)
    storage.project(project_id)
    return suggest_cast([c["text"] for c in storage.chapters(project_id) if c["included"]])


# ---- cover, music and ambience ----

def save_picture(data: bytes, folder: Path, slot: str) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{slot}-{new_id()[:8]}.jpg"
    try:
        with Image.open(io.BytesIO(data)) as image:
            if min(image.size) < 300 or max(image.size) > 12_000:
                raise SonoraError("Use a picture between 300 and 12,000 pixels on each side.")
            image.convert("RGB").save(folder / filename, "JPEG", quality=94)
    except (OSError, Image.DecompressionBombError):
        raise SonoraError("This file isn't a picture Sonora can open. Use JPG, PNG or WebP.") from None
    return filename


@router.put("/{project_id}/assets/{slot}")
async def upload_asset(request: Request, project_id: str, slot: str, file: UploadFile = File(...)):
    storage = store(request)
    storage.project(project_id)
    if slot != "cover" and slot not in AUDIO_SLOTS:
        raise NotFound("There is no such file slot.")
    data = await read_limited(file, storage.config.max_asset_bytes)

    def work():
        folder = storage.config.project_dir(project_id) / "assets"
        folder.mkdir(parents=True, exist_ok=True)
        unique = f"{slot}-{new_id()[:8]}"
        if slot == "cover":
            filename = save_picture(data, folder, slot)
        else:
            filename = f"{unique}.flac"
            try:
                # Re-encoding proves the file is audio and drops anything else inside it.
                ffmpeg.run(["-i", "pipe:0", "-map", "0:a:0", "-ar", "44100", "-sample_fmt", "s16",
                            folder / filename], stdin=data)
            except SonoraError as error:
                (folder / filename).unlink(missing_ok=True)
                if error.status == 503:
                    raise
                raise SonoraError("This file isn't audio Sonora can open. Use MP3, WAV, FLAC or OGG.") from error
        previous = storage.set_asset(project_id, slot, filename)
        if previous:
            (folder / previous).unlink(missing_ok=True)
        return project_detail(storage, storage.project(project_id))

    return await run_in_threadpool(work)


@router.get("/{project_id}/assets/{slot}")
def get_asset(request: Request, project_id: str, slot: str):
    storage = store(request)
    filename = storage.project(project_id)["settings"].assets.get(slot)
    if not filename:
        raise NotFound("Nothing has been added here.")
    return FileResponse(storage.config.project_dir(project_id) / "assets" / filename)


@router.delete("/{project_id}/assets/{slot}")
def delete_asset(request: Request, project_id: str, slot: str):
    storage = store(request)
    storage.project(project_id)
    previous = storage.set_asset(project_id, slot, None)
    if previous:
        (storage.config.project_dir(project_id) / "assets" / previous).unlink(missing_ok=True)
    return project_detail(storage, storage.project(project_id))


# ---- chapters ----

class ChapterPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    text: str | None = Field(None, max_length=5_000_000)
    included: bool | None = None
    settings: ChapterSettings | None = None


class NewChapter(BaseModel):
    title: str = Field("New chapter", max_length=200)
    text: str = Field("", max_length=5_000_000)
    position: int = Field(0, ge=0)
    credits: bool = False


class Split(BaseModel):
    at: int = Field(gt=0)
    title: str = Field("New chapter", max_length=200)


class Order(BaseModel):
    ids: list[str]


def full_chapter(storage: Storage, project_id: str, chapter_id: str) -> dict:
    chapter = storage.chapter(project_id, chapter_id)
    return {**chapter_summary(storage, storage.project(project_id), chapter), "text": chapter["text"]}


@router.post("/{project_id}/chapters", status_code=201)
def add_chapter(request: Request, project_id: str, body: NewChapter):
    storage = store(request)
    storage.project(project_id)
    position = min(body.position, len(storage.chapters(project_id)))
    chapter_id = storage.add_chapter(project_id, position, title=body.title, text=body.text,
                                     kind="credits" if body.credits else "chapter")
    return full_chapter(storage, project_id, chapter_id)


@router.put("/{project_id}/chapters/order")
def reorder_chapters(request: Request, project_id: str, order: Order):
    storage = store(request)
    storage.project(project_id)
    if not storage.reorder(project_id, order.ids):
        raise Conflict("The chapter list changed in the meantime. Reload the page and try again.")
    return project_detail(storage, storage.project(project_id))


@router.get("/{project_id}/chapters/{chapter_id}")
def get_chapter(request: Request, project_id: str, chapter_id: str):
    return full_chapter(store(request), project_id, chapter_id)


@router.patch("/{project_id}/chapters/{chapter_id}")
def update_chapter(request: Request, project_id: str, chapter_id: str, patch: ChapterPatch):
    storage = store(request)
    storage.chapter(project_id, chapter_id)
    fields = {name: getattr(patch, name) for name in patch.model_fields_set if getattr(patch, name) is not None}
    if patch.settings and patch.settings.voice:
        request.app.state.engine.resolve(patch.settings.voice)
    if fields:
        storage.update_chapter(chapter_id, **fields)
    return full_chapter(storage, project_id, chapter_id)


@router.post("/{project_id}/chapters/{chapter_id}/original")
def restore_original(request: Request, project_id: str, chapter_id: str):
    storage = store(request)
    chapter = storage.chapter(project_id, chapter_id)
    storage.update_chapter(chapter_id, title=chapter["original_title"], text=chapter["original_text"])
    return full_chapter(storage, project_id, chapter_id)


@router.post("/{project_id}/chapters/{chapter_id}/split")
def split_chapter(request: Request, project_id: str, chapter_id: str, body: Split):
    storage = store(request)
    require_idle(storage, project_id)
    chapter = storage.chapter(project_id, chapter_id)
    first, second = chapter["text"][:body.at].strip(), chapter["text"][body.at:].strip()
    if not first or not second:
        raise SonoraError("Put the cursor where the new chapter should begin, with text on both sides.")
    storage.split_chapter(chapter, first, second, body.title)
    return project_detail(storage, storage.project(project_id))


@router.post("/{project_id}/chapters/{chapter_id}/merge-next")
def merge_chapter(request: Request, project_id: str, chapter_id: str):
    storage = store(request)
    require_idle(storage, project_id)
    chapters = storage.chapters(project_id)
    index = next((i for i, c in enumerate(chapters) if c["id"] == chapter_id), None)
    if index is None:
        raise NotFound("This chapter doesn't exist any more.")
    if index + 1 >= len(chapters):
        raise SonoraError("This is the last chapter, so there is nothing to join it with.")
    first, second = chapters[index], chapters[index + 1]
    text = "\n\n".join(part for part in (first["text"], second["title"], second["text"]) if part.strip())
    storage.merge_chapters(first, second, text)
    return project_detail(storage, storage.project(project_id))


@router.get("/{project_id}/chapters/{chapter_id}/audio")
def chapter_audio(request: Request, project_id: str, chapter_id: str):
    storage = store(request)
    render = storage.chapter(project_id, chapter_id)["render"]
    path = storage.config.project_dir(project_id) / "audio" / render["listen"] if render else None
    if path is None or not path.is_file():
        raise NotFound("This chapter hasn't been narrated yet.")
    return FileResponse(path, media_type="audio/mpeg")


@router.get("/{project_id}/chapters/{chapter_id}/marks")
def chapter_marks(request: Request, project_id: str, chapter_id: str):
    render = store(request).chapter(project_id, chapter_id)["render"]
    return render["marks"] if render else []
