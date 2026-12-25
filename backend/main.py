import io
import json
import re
import uuid
import zipfile
import shutil
import subprocess

from datetime import datetime, timezone
from pathlib import Path

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    Form,
    HTTPException,
    BackgroundTasks,
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.core.extractor import extract_chapters
from app.core.speech import generate_audio


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MAX_BOOK_CHARACTERS = 50000
MAX_UPLOAD_SIZE = 25 * 1024 * 1024

ALLOWED_EXTENSIONS = {".pdf", ".epub", ".txt"}

VOICE_DEFAULT = "en-US-AriaNeural"
ALLOWED_VOICES = {
    "en-US-AriaNeural",
    "en-US-GuyNeural",
    "en-US-JennyNeural",
    "en-GB-RyanNeural",
}

FFMPEG_PATH = (
    shutil.which("ffmpeg")
    or r"C:\Program Files\Softdeluxe\Free Download Manager\ffmpeg.exe"
)

app = FastAPI(title="Sonora Audiobook API")


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def _safe_filename(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_-]+", "-", value)
    value = value.strip("-_")

    return value[:70] or "chapter"


def _metadata_path(audiobook_id: str) -> Path:

    if not re.fullmatch(r"[a-f0-9-]{36}", audiobook_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid audiobook ID."
        )

    return OUTPUT_DIR / f"{audiobook_id}.json"


def _load_metadata(audiobook_id: str) -> dict:

    path = _metadata_path(audiobook_id)

    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Audiobook not found."
        )

    try:
        return json.loads(
            path.read_text(encoding="utf-8")
        )

    except (OSError, json.JSONDecodeError):
        raise HTTPException(
            status_code=500,
            detail="Audiobook metadata is unreadable."
        )


def _save_metadata(metadata: dict) -> None:

    path = _metadata_path(metadata["id"])

    temp_path = path.with_suffix(".json.tmp")

    temp_path.write_text(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temp_path.replace(path)


def _audio_url(filename: str) -> str:
    return f"/audio/{filename}"


def _public_chapter(chapter: dict) -> dict:

    return {
        key: value
        for key, value in chapter.items()
        if key != "text"
    }


# ==========================================
# AUDIOBOOK PROCESSING
# ==========================================

async def _process_book(audiobook_id: str):

    try:

        metadata = _load_metadata(audiobook_id)

        metadata["status"] = "processing"

        metadata["started_at"] = (
            datetime.now(timezone.utc).isoformat()
        )

        _save_metadata(metadata)

        for chapter in metadata["chapters"]:

            if chapter["status"] == "completed":
                continue

            chapter["status"] = "processing"

            metadata["current_chapter"] = chapter["index"]

            _save_metadata(metadata)

            filename = chapter["audio_filename"]

            output_path = OUTPUT_DIR / filename

            try:

                await generate_audio(
                    chapter["text"],
                    output_path,
                    metadata["voice"]
                )

                chapter["status"] = "completed"

                chapter["audio_url"] = _audio_url(filename)

                chapter["error"] = None

                metadata["completed_chapters"] += 1

            except Exception as error:

                chapter["status"] = "failed"

                chapter["error"] = str(error)[:500]

                metadata["failed_chapters"] += 1

            metadata["progress_percent"] = round(
                (
                    metadata["completed_chapters"]
                    + metadata["failed_chapters"]
                )
                / max(metadata["chapter_count"], 1)
                * 100
            )

            _save_metadata(metadata)

        # Final job status

        if metadata["failed_chapters"] == 0:

            metadata["status"] = "completed"

        elif metadata["completed_chapters"] > 0:

            metadata["status"] = "completed_with_errors"

        else:

            metadata["status"] = "failed"

        metadata["finished_at"] = (
            datetime.now(timezone.utc).isoformat()
        )

        metadata["current_chapter"] = None

        _save_metadata(metadata)

    except Exception as error:

        try:

            metadata = _load_metadata(audiobook_id)

            metadata["status"] = "failed"

            metadata["error"] = str(error)[:500]

            metadata["finished_at"] = (
                datetime.now(timezone.utc).isoformat()
            )

            _save_metadata(metadata)

        except Exception:
            pass


# ==========================================
# STARTUP
# ==========================================

@app.on_event("startup")
def mark_interrupted_jobs():

    for metadata_file in OUTPUT_DIR.glob("*.json"):

        try:

            data = json.loads(
                metadata_file.read_text(encoding="utf-8")
            )

            if data.get("status") in {"queued", "processing"}:

                data["status"] = "interrupted"

                data["error"] = (
                    "The server restarted during generation. "
                    "Please upload the book again."
                )

                metadata_file.write_text(
                    json.dumps(
                        data,
                        ensure_ascii=False,
                        indent=2
                    ),
                    encoding="utf-8"
                )

        except (OSError, json.JSONDecodeError):
            continue


# ==========================================
# HEALTH AND SYSTEM CHECKS
# ==========================================

@app.get("/api/health")
def health():

    return {
        "status": "online",
        "message": "Sonora API is running"
    }


@app.get("/api/system/checks")
def system_checks():

    available = (
        FFMPEG_PATH is not None
        and Path(FFMPEG_PATH).is_file()
    )

    return {
        "ffmpeg_available": available,
        "ffmpeg_path": FFMPEG_PATH if available else None
    }


# ==========================================
# UPLOAD AND GENERATE AUDIOBOOK
# ==========================================

@app.post("/api/generate", status_code=202)
async def generate_audiobook(

    background_tasks: BackgroundTasks,

    file: UploadFile = File(...),

    voice: str = Form(VOICE_DEFAULT),

):

    original_name = Path(
        file.filename or "audiobook.txt"
    ).name

    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, EPUB and TXT files are supported."
        )

    if voice not in ALLOWED_VOICES:
        raise HTTPException(
            status_code=400,
            detail="The selected narrator is not available."
        )

    content = await file.read(MAX_UPLOAD_SIZE + 1)

    if not content:

        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty."
        )

    if len(content) > MAX_UPLOAD_SIZE:

        raise HTTPException(
            status_code=413,
            detail="The upload exceeds the 25 MB MVP limit."
        )

    class NamedBytesIO(io.BytesIO):

        def __init__(self, data, name):

            super().__init__(data)

            self.name = name

    try:

        chapters = extract_chapters(
            NamedBytesIO(content, original_name)
        )

    except (ValueError, RuntimeError):
        raise HTTPException(
            status_code=400,
            detail="Could not read this book. Check that the file is a valid, unencrypted PDF, EPUB or TXT."
        )
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="The uploaded book could not be processed."
        )

    chapters = [

        {
            "title": str(
                item.get("title") or f"Chapter {index}"
            ),

            "text": item.get("text", "").strip()
        }

        for index, item in enumerate(chapters, start=1)

        if item.get("text", "").strip()

    ]

    if not chapters:

        raise HTTPException(
            status_code=400,
            detail="No readable text was found in this file."
        )

    total_characters = sum(
        len(item["text"]) for item in chapters
    )

    if total_characters > MAX_BOOK_CHARACTERS:

        raise HTTPException(
            status_code=400,
            detail="This MVP supports up to 50,000 characters per audiobook."
        )

    audiobook_id = str(uuid.uuid4())

    chapter_records = []

    for index, chapter in enumerate(chapters, start=1):

        filename = (
            f"{audiobook_id}_chapter_{index:03d}_"
            f"{_safe_filename(chapter['title'])}.mp3"
        )

        chapter_records.append({

            "index": index,

            "title": chapter["title"],

            "characters": len(chapter["text"]),

            "status": "queued",

            "audio_url": None,

            "audio_filename": filename,

            "error": None,

            "text": chapter["text"],

        })

    metadata = {

        "id": audiobook_id,

        "title": Path(original_name).stem,

        "original_filename": original_name,

        "voice": voice,

        "characters": total_characters,

        "chapter_count": len(chapter_records),

        "created_at": datetime.now(timezone.utc).isoformat(),

        "status": "queued",

        "progress_percent": 0,

        "completed_chapters": 0,

        "failed_chapters": 0,

        "current_chapter": None,

        "audio_url": None,

        "merged_audio_filename": None,

        "chapters": chapter_records,

    }

    _save_metadata(metadata)

    background_tasks.add_task(
        _process_book,
        audiobook_id
    )

    public_metadata = {
        **metadata,

        "chapters": [
            _public_chapter(item)
            for item in chapter_records
        ]
    }

    return {
        "success": True,
        **public_metadata
    }


# ==========================================
# AUDIOBOOK LIBRARY
# ==========================================

@app.get("/api/audiobooks")
def get_audiobooks():

    results = []

    for metadata_file in OUTPUT_DIR.glob("*.json"):

        try:

            data = json.loads(
                metadata_file.read_text(encoding="utf-8")
            )

            results.append({

                key: data.get(key)

                for key in (

                    "id",
                    "title",
                    "audio_url",
                    "characters",
                    "chapter_count",
                    "created_at",
                    "status",
                    "progress_percent",
                    "completed_chapters",
                    "failed_chapters",

                )

            })

        except (OSError, json.JSONDecodeError):
            continue

    return sorted(
        results,
        key=lambda item: item.get("created_at") or "",
        reverse=True
    )


@app.get("/api/audiobooks/{audiobook_id}")
def get_audiobook(audiobook_id: str):

    data = _load_metadata(audiobook_id)

    data["chapters"] = [
        _public_chapter(item)
        for item in data.get("chapters", [])
    ]

    return data


# ==========================================
# PROGRESS TRACKING
# ==========================================

@app.get("/api/audiobooks/{audiobook_id}/progress")
def get_progress(audiobook_id: str):

    data = _load_metadata(audiobook_id)

    return {

        "id": audiobook_id,

        "status": data.get("status"),

        "progress_percent": data.get("progress_percent", 0),

        "completed_chapters": data.get("completed_chapters", 0),

        "failed_chapters": data.get("failed_chapters", 0),

        "chapter_count": data.get("chapter_count", 0),

        "current_chapter": data.get("current_chapter"),

        "error": data.get("error"),

        "chapters": [
            _public_chapter(item)
            for item in data.get("chapters", [])
        ]

    }


# ==========================================
# CHAPTER ENDPOINTS
# ==========================================

@app.get("/api/audiobooks/{audiobook_id}/chapters")
def get_audiobook_chapters(audiobook_id: str):

    data = _load_metadata(audiobook_id)

    return [
        _public_chapter(item)
        for item in data.get("chapters", [])
    ]


@app.get("/api/audiobooks/{audiobook_id}/chapters/{chapter_index}/download")
def download_chapter(audiobook_id: str, chapter_index: int):
    data = _load_metadata(audiobook_id)

    for chapter in data.get("chapters", []):
        if chapter.get("index") == chapter_index:
            if chapter.get("status") != "completed":
                raise HTTPException(
                    status_code=409,
                    detail="This chapter is not ready to download."
                )

            audio_path = OUTPUT_DIR / chapter["audio_filename"]
            if not audio_path.is_file():
                raise HTTPException(
                    status_code=404,
                    detail="Chapter audio file was not found."
                )

            filename = (
                f"{chapter_index:03d} - "
                f"{_safe_filename(chapter.get('title') or 'chapter')}.mp3"
            )
            return FileResponse(
                audio_path,
                media_type="audio/mpeg",
                filename=filename
            )

    raise HTTPException(status_code=404, detail="Chapter not found.")


@app.get("/api/audiobooks/{audiobook_id}/chapters/{chapter_index}")
def get_chapter(audiobook_id: str, chapter_index: int):

    data = _load_metadata(audiobook_id)

    for chapter in data.get("chapters", []):

        if chapter["index"] == chapter_index:

            return _public_chapter(chapter)

    raise HTTPException(
        status_code=404,
        detail="Chapter not found."
    )


# ==========================================
# MERGE CHAPTERS INTO ONE AUDIOBOOK
# ==========================================

@app.post("/api/audiobooks/{audiobook_id}/merge")
def merge_audiobook(audiobook_id: str):

    data = _load_metadata(audiobook_id)

    if data.get("status") != "completed":

        raise HTTPException(
            status_code=409,
            detail="All chapters must finish generating successfully before merging."
        )

    chapters = sorted(
        data.get("chapters", []),
        key=lambda item: item["index"]
    )

    if not chapters:

        raise HTTPException(
            status_code=409,
            detail="No chapters are available."
        )

    if any(
        item.get("status") != "completed"
        for item in chapters
    ):

        raise HTTPException(
            status_code=409,
            detail="Every chapter must be generated successfully before merging."
        )

    # Find FFmpeg

    possible_paths = [

        shutil.which("ffmpeg"),

        r"C:\Program Files\Softdeluxe\Free Download Manager\ffmpeg.exe",

    ]

    ffmpeg = next(

        (
            path for path in possible_paths

            if path and Path(path).is_file()

        ),

        None

    )

    if not ffmpeg:

        raise HTTPException(
            status_code=503,
            detail="FFmpeg could not be located."
        )

    list_path = OUTPUT_DIR / f"{audiobook_id}_merge_list.txt"

    merged_filename = f"{audiobook_id}_complete.mp3"

    merged_path = OUTPUT_DIR / merged_filename

    try:

        lines = []

        for item in chapters:

            audio_path = OUTPUT_DIR / item["audio_filename"]

            if not audio_path.is_file():

                raise HTTPException(
                    status_code=409,
                    detail=f"Missing audio for chapter {item['index']}."
                )

            # FFmpeg concat list uses forward-slash paths.

            escaped = (
                str(audio_path.resolve())
                .replace("\\", "/")
                .replace("'", "'\\''")
            )

            lines.append(f"file '{escaped}'")

        list_path.write_text(
            "\n".join(lines),
            encoding="utf-8"
        )

        result = subprocess.run(

            [

                ffmpeg,

                "-y",

                "-f", "concat",

                "-safe", "0",

                "-i", str(list_path),

                "-c", "copy",

                str(merged_path)

            ],

            capture_output=True,

            text=True,

            timeout=600

        )

        if result.returncode != 0:

            raise RuntimeError(
                result.stderr[-2000:]
            )

        if (
            not merged_path.is_file()
            or merged_path.stat().st_size == 0
        ):

            raise RuntimeError(
                "FFmpeg did not produce a valid merged audiobook."
            )

    except HTTPException:
        raise

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Could not merge chapters: {error}"
        )

    finally:

        list_path.unlink(missing_ok=True)

    data["merged_audio_filename"] = merged_filename

    data["audio_url"] = _audio_url(merged_filename)

    _save_metadata(data)

    return {

        "success": True,

        "message": "Audiobook merged successfully!",

        "audio_url": data["audio_url"],

        "filename": merged_filename

    }


# ==========================================
# DOWNLOAD ALL CHAPTERS AS ZIP
# ==========================================

@app.get("/api/audiobooks/{audiobook_id}/download")
def download_chapters_zip(audiobook_id: str):

    data = _load_metadata(audiobook_id)

    chapters = sorted(
        data.get("chapters", []),
        key=lambda item: item["index"]
    )

    available = [

        item for item in chapters

        if (
            item.get("status") == "completed"

            and (
                OUTPUT_DIR / item["audio_filename"]
            ).is_file()
        )

    ]

    if not available:

        raise HTTPException(
            status_code=409,
            detail="No completed chapter audio is available yet."
        )

    zip_path = OUTPUT_DIR / f"{audiobook_id}_chapters.zip"

    with zipfile.ZipFile(
        zip_path,
        "w",
        compression=zipfile.ZIP_DEFLATED
    ) as archive:

        for item in available:

            archive.write(

                OUTPUT_DIR / item["audio_filename"],

                arcname=(
                    f"{item['index']:03d} - "
                    f"{_safe_filename(item['title'])}.mp3"
                )

            )

    return FileResponse(

        zip_path,

        media_type="application/zip",

        filename=(
            f"{_safe_filename(data['title'])}_chapters.zip"
        )

    )


# ==========================================
# SERVE AUDIO FILES
# ==========================================

@app.get("/audio/{filename}")
def serve_audio(filename: str):

    if not re.fullmatch(
        r"[a-zA-Z0-9_-]+\.mp3",
        filename
    ):

        raise HTTPException(
            status_code=404,
            detail="Audio file not found."
        )

    path = OUTPUT_DIR / filename

    if not path.is_file():

        raise HTTPException(
            status_code=404,
            detail="Audio file not found."
        )

    return FileResponse(

        path,

        media_type="audio/mpeg",

        filename=filename

    )