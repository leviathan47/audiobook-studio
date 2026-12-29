"""Bring audiobooks made with the first version of Sonora (the output/ folder) into the library."""

import json
import logging
import re
import shutil
from pathlib import Path

from .audio.ffmpeg import find
from .audio.render import _write_peaks, decode
from .settings import Narration, ProjectSettings
from .storage import Storage, new_id

log = logging.getLogger("sonora.legacy")


def import_legacy(storage: Storage) -> int:
    """Copies only. The old folder is never changed."""
    folder = storage.config.legacy_output_dir
    if not folder.is_dir() or find() is None:
        return 0
    count = 0
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            legacy_id = data["id"]
            if not re.fullmatch(r"[a-f0-9-]{36}", legacy_id) or storage.has_legacy(legacy_id):
                continue
            _import_one(storage, folder, data)
            count += 1
        except Exception:
            log.exception("could not import an old audiobook", extra={"file": path.name})
    return count


def _import_one(storage: Storage, folder: Path, data: dict) -> None:
    project_id = new_id()
    audio = storage.config.project_dir(project_id) / "audio"
    audio.mkdir(parents=True)
    chapters = []
    for item in data["chapters"]:
        title, text = str(item.get("title") or "Chapter"), item.get("text") or ""
        first, _, rest = text.partition("\n")
        if first.strip() == title.strip():
            text = rest.strip()
        chapter_id, render = new_id(), None
        source = folder / Path(item.get("audio_filename") or "missing").name
        if item.get("status") == "completed" and source.is_file():
            name = f"{chapter_id}-legacy.mp3"
            shutil.copy2(source, audio / name)
            render = {"file": name, "listen": name, "duration": round(len(decode(source)) / 2 / 44100, 3),
                      "marks": [], "peaks": _write_peaks(source, None), "levels": {}, "checks": [], "plan": "",
                      "legacy": True}
        chapters.append({"id": chapter_id, "title": title, "text": text, "render": render})
    settings = ProjectSettings(narration=Narration(voice=f"edge:{data.get('voice') or 'en-US-AriaNeural'}"))
    storage.create_project(
        project_id=project_id, title=data.get("title") or "Untitled", source_name=data.get("original_filename") or "",
        settings=settings, chapters=chapters, legacy_id=data["id"], created_at=data.get("created_at"),
        report={"format": "", "warnings": ["This audiobook was made with the first version of Sonora."],
                "removed": [], "repairs": []})
