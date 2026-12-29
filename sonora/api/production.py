"""Voices, jobs, exports and system information."""

import shutil
import zipfile
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from .. import __version__
from ..audio import ffmpeg
from ..errors import Conflict, NotFound, SonoraError
from ..ingest.ocr import LANGUAGES
from ..jobs.exporting import FORMATS, safe_name
from ..jobs.narrate import chapter_state
from ..jobs.reading import require_untouched
from ..painting import scene, tools
from ..publishing import artwork, metadata
from ..tts.base import TTSError
from .projects import store
from .views import estimate

router = APIRouter(prefix="/api")

SAMPLES = {
    "en": "It was a quiet evening, and the last train had already gone. She opened the book and began to read.",
    "hi": "वह एक शांत शाम थी, और आख़िरी गाड़ी जा चुकी थी। उसने किताब खोली और पढ़ना शुरू किया।",
    "es": "Era una tarde tranquila y el último tren ya se había ido. Abrió el libro y empezó a leer.",
    "fr": "C'était un soir tranquille et le dernier train était déjà parti. Elle ouvrit le livre et se mit à lire.",
    "de": "Es war ein stiller Abend, und der letzte Zug war schon fort. Sie schlug das Buch auf und begann zu lesen.",
}


@router.get("/health")
def health():
    return {"status": "online", "version": __version__}


@router.get("/system")
def system(request: Request):
    config = store(request).config
    return {"version": __version__, "ffmpeg": ffmpeg.status(), "engines": request.app.state.engine.describe(),
            "data_dir": str(config.data_dir), "free_bytes": shutil.disk_usage(config.data_dir).free}


@router.get("/voices")
def voices(request: Request):
    return [voice.as_dict() for voice in request.app.state.engine.voices()]


class Preview(BaseModel):
    voice: str = Field(max_length=200)
    rate: int = Field(0, ge=-50, le=50)
    pitch: int = Field(0, ge=-50, le=50)
    text: str = Field("", max_length=400)


@router.post("/voices/preview")
def preview(request: Request, body: Preview):
    name = body.voice.partition(":")[2]
    text = body.text.strip() or SAMPLES.get(name[:2].lower(), SAMPLES["en"])
    try:
        speech = request.app.state.engine.speak(text, body.voice, body.rate, body.pitch)
    except TTSError as error:
        raise SonoraError(error.message, status=502) from error
    return FileResponse(speech.path, media_type="audio/flac" if speech.path.suffix == ".flac" else "audio/mpeg")


# ---- jobs ----

class Narrate(BaseModel):
    chapters: list[str] | None = None


class Export(BaseModel):
    formats: list[Literal["m4b", "mp3", "chapters_mp3", "aac", "wav", "chapters_wav"]] = Field(min_length=1)


class Publishing(BaseModel):
    video: bool = True


def submit(request: Request, project_id: str, type: str, params: dict) -> dict:
    storage = store(request)
    project = storage.project(project_id)
    found = ffmpeg.status()
    if type == "read":
        if not project["report"].get("scanned"):
            raise Conflict("This book has no scanned pages left to read.")
        require_untouched(storage, project_id)
    elif found["path"] is None:
        raise SonoraError(found["reason"], status=503)
    if type == "animate":
        if not storage.chapters(project_id):
            raise Conflict("This book has no chapters yet.")
        have = tools.status(storage.config)
        if not have["possible"]:
            raise SonoraError("The painting tools only work in Windows for now.")
        if not have["ready"] and not params["download"]:
            raise Conflict("The painting tools have to be downloaded first.")
    if type in ("export", "publish"):
        if not project["settings"].rights:
            raise SonoraError("Say what right you have to this book first.")
        chapters = [c for c in storage.chapters(project_id) if c["included"]]
        waiting = sum(chapter_state(storage, project, c) != "ready" for c in chapters)
        if waiting or not chapters:
            raise Conflict(f"{waiting or 'All'} chapters still need narrating before you can export.")
    job = request.app.state.jobs.submit(project_id, type, params)
    if job is None:
        raise Conflict("This is already in the queue.")
    return job


@router.post("/projects/{project_id}/narrate", status_code=202)
def narrate(request: Request, project_id: str, body: Narrate):
    return submit(request, project_id, "narrate", body.model_dump())


@router.post("/projects/{project_id}/export", status_code=202)
def export(request: Request, project_id: str, body: Export):
    return submit(request, project_id, "export", body.model_dump())


@router.post("/projects/{project_id}/publish", status_code=202)
def publish(request: Request, project_id: str, body: Publishing):
    return submit(request, project_id, "publish", body.model_dump())


# ---- the book's animation ----

class Scene(BaseModel):
    title: str = Field("", max_length=120)
    chapter: str = Field("", max_length=300)
    description: str = Field(min_length=10, max_length=2500)
    figures: int | None = Field(None, ge=0, le=4)


class Animate(BaseModel):
    scene: Scene | None = None  # None: Sonora reads the book and chooses
    download: bool = False


@router.post("/projects/{project_id}/animate", status_code=202)
def animate(request: Request, project_id: str, body: Animate):
    return submit(request, project_id, "animate", body.model_dump())


def scene_view(request: Request, project_id: str, state: dict) -> dict:
    return {**state, "tools": tools.status(store(request).config)}


def project_root(request: Request, project_id: str) -> Path:
    storage = store(request)
    storage.project(project_id)
    return storage.config.project_dir(project_id)


@router.get("/projects/{project_id}/scene")
def get_scene(request: Request, project_id: str):
    return scene_view(request, project_id, scene.load(project_root(request, project_id)))


@router.put("/projects/{project_id}/scene/{painting}")
def show_painting(request: Request, project_id: str, painting: str):
    return scene_view(request, project_id, scene.show(project_root(request, project_id), painting))


@router.delete("/projects/{project_id}/scene/{painting}")
def remove_painting(request: Request, project_id: str, painting: str):
    return scene_view(request, project_id, scene.remove(project_root(request, project_id), painting))


@router.get("/projects/{project_id}/scene/{painting}/{name}")
def scene_file(request: Request, project_id: str, painting: str, name: str):
    return FileResponse(scene.file(project_root(request, project_id), painting, name),
                        headers={"Cache-Control": "private, max-age=31536000"})


class Reading(BaseModel):
    language: Literal[tuple(LANGUAGES)] = "eng"


@router.get("/paintings")
def paintings():
    return list(artwork.PAINTINGS.values())


@router.get("/paintings/{name}")
def painting(name: str):
    if name not in artwork.PAINTINGS:
        raise NotFound("There is no such painting.")
    return FileResponse(artwork.painting_file(name), headers={"Cache-Control": "private, max-age=31536000"})


@router.get("/reading-languages")
def reading_languages():
    return [{"id": item["id"], "name": item["name"]} for item in LANGUAGES.values()]


@router.post("/projects/{project_id}/read", status_code=202)
def read(request: Request, project_id: str, body: Reading):
    """Recognise the text on scanned pages."""
    return submit(request, project_id, "read", body.model_dump())


@router.get("/jobs")
def list_jobs(request: Request, project_id: str | None = None, active: bool = False):
    return store(request).jobs(project_id=project_id, active=active)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(request: Request, job_id: str):
    storage = store(request)
    storage.job(job_id)
    request.app.state.jobs.cancel(job_id)
    return storage.job(job_id)


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry_job(request: Request, job_id: str):
    job = store(request).job(job_id)
    if job["status"] not in ("failed", "cancelled"):
        raise Conflict("Only a failed or cancelled job can be retried.")
    return submit(request, job["project_id"], job["type"], job["params"])


# ---- finished files ----

def export_root(request: Request, project_id: str, group: str) -> Path:
    storage = store(request)
    storage.project(project_id)
    if group not in ("audio", "publish"):
        raise NotFound("There is no such export.")
    return storage.config.project_dir(project_id) / "exports" / group


def exported_files(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*") if path.is_file()) if root.is_dir() else []


@router.get("/export-formats")
def export_formats():
    return [{"id": key, "label": label} for key, label in FORMATS.items()]


@router.get("/projects/{project_id}/exports")
def list_exports(request: Request, project_id: str):
    result = {}
    for group in ("audio", "publish"):
        root = export_root(request, project_id, group)
        files = exported_files(root)
        result[group] = {
            "files": [{"name": path.relative_to(root).as_posix(), "bytes": path.stat().st_size} for path in files],
            "created": max((path.stat().st_mtime for path in files), default=None),
        }
    return result


@router.get("/projects/{project_id}/exports/{group}/file/{name:path}")
def download_file(request: Request, project_id: str, group: str, name: str, inline: bool = False):
    root = export_root(request, project_id, group)
    # Only names that are really in the folder can match, so ".." can't escape it.
    path = next((p for p in exported_files(root) if p.relative_to(root).as_posix() == name), None)
    if path is None:
        raise NotFound("This file doesn't exist. Export the book again.")
    return FileResponse(path, filename=path.name, content_disposition_type="inline" if inline else "attachment")


class _Pipe:
    """Collects what the zip writer produces so it can be sent straight to the browser."""

    def __init__(self):
        self.parts: list[bytes] = []

    def write(self, data) -> int:
        self.parts.append(bytes(data))
        return len(data)

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        data = b"".join(self.parts)
        self.parts.clear()
        return data


@router.get("/projects/{project_id}/exports/{group}/zip")
def download_zip(request: Request, project_id: str, group: str):
    root = export_root(request, project_id, group)
    files = exported_files(root)
    if not files:
        raise NotFound("Nothing has been exported yet.")
    title = store(request).project(project_id)["title"]

    def stream():
        pipe = _Pipe()
        with zipfile.ZipFile(pipe, "w", zipfile.ZIP_STORED) as archive:
            for path in files:
                with path.open("rb") as source, \
                        archive.open(path.relative_to(root).as_posix(), "w", force_zip64=True) as target:
                    while chunk := source.read(1 << 20):
                        target.write(chunk)
                        yield pipe.take()
        yield pipe.take()

    name = quote(f"{safe_name(title, 'Audiobook')}.zip")
    return StreamingResponse(stream(), media_type="application/zip",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


@router.get("/projects/{project_id}/publishing")
def publishing_preview(request: Request, project_id: str):
    """Title, description, tags and times as they would be written now, using estimates where audio is missing."""
    storage = store(request)
    project = storage.project(project_id)
    settings, clock, starts = project["settings"], 0.0, []
    for chapter in storage.chapters(project_id):
        if chapter["included"]:
            starts.append((chapter["title"], clock))
            length = chapter["render"]["duration"] if chapter["render"] else estimate(
                len(chapter["text"]), settings.narration.rate)
            clock += length + settings.audio.chapter_gap
    return metadata.build(project, starts, clock)
