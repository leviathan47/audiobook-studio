"""Export jobs: audio files, and the kit for publishing to a video site."""

import hashlib
import json
import re
import shutil
from pathlib import Path

from .. import __version__
from ..audio import ffmpeg
from ..audio.assemble import Assembly, assemble
from ..errors import Conflict
from ..painting import scene
from ..publishing import artwork, metadata, subtitles, video
from ..storage import Storage, new_id, now
from .manager import JobContext
from .narrate import chapter_state

FORMATS = {
    "m4b": "Audiobook with chapters (M4B)",
    "mp3": "Whole book (MP3)",
    "chapters_mp3": "One MP3 for each chapter",
    "aac": "Whole book (AAC)",
    "wav": "Whole book, uncompressed (WAV)",
    "chapters_wav": "One WAV for each chapter",
}


# Thousands of bits a second. A voice needs far less than music, so even the smallest stays easy to understand.
AUDIO_SIZES = {
    "best": {"m4b": 96, "mp3": 192, "aac": 128},
    "small": {"m4b": 64, "mp3": 96, "aac": 64},
    "smallest": {"m4b": 40, "mp3": 56, "aac": 40},
}


def safe_name(value: str, fallback: str) -> str:
    """A file name that works on Windows, macOS and Linux, keeping non-English letters."""
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", value)
    value = " ".join(value.split())[:80].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", value):
        value = f"_{value}"
    return value or fallback


def _tags(values: dict) -> list[str]:
    return [part for key, value in values.items() if value for part in ("-metadata", f"{key}={value}")]


def _escape(value: str) -> str:
    return re.sub(r"([=;#\\\n])", r"\\\1", value)


def chapter_metadata(assembly: Assembly) -> str:
    """FFmpeg's chapter list. Each chapter runs until the next one starts, so there are no holes."""
    lines = [";FFMETADATA1"]
    tracks = assembly.tracks
    for index, track in enumerate(tracks):
        end = tracks[index + 1].start if index + 1 < len(tracks) else assembly.duration
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={round(track.start * 1000)}", f"END={round(end * 1000)}",
                  f"title={_escape(track.title)}"]
    return "\n".join(lines) + "\n"


def _swap_in(finished: Path, target: Path) -> None:
    """Replace an earlier export only once the new one is complete."""
    old = target.with_name(f".old-{new_id()}")
    if target.exists():
        target.replace(old)
    finished.replace(target)
    shutil.rmtree(old, ignore_errors=True)


def _start(storage: Storage, context: JobContext):
    project = storage.project(context.project_id)
    if not project["settings"].rights:
        raise Conflict("Say what right you have to this book first. It's on the Export page.")
    chapters = [c for c in storage.chapters(project["id"]) if c["included"]]
    states = {c["id"]: chapter_state(storage, project, c) for c in chapters}
    waiting = [c["title"] for c in chapters if states[c["id"]] != "ready"]
    if waiting:
        raise Conflict(f"{len(waiting)} chapters still need narrating, starting with \"{waiting[0]}\".")
    root = storage.config.project_dir(project["id"])
    work = root / "exports" / f".work-{context.job['id']}"
    shutil.rmtree(work, ignore_errors=True)
    (work / "out").mkdir(parents=True)
    return project, chapters, root, work


def make_export(storage: Storage):
    def export(context: JobContext) -> str:
        wanted = [f for f in FORMATS if f in context.params["formats"]]
        project, chapters, root, work = _start(storage, context)
        try:
            return _export(context, project, chapters, root, work, wanted)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return export


def _export(context, project, chapters, root, work, wanted) -> str:
    settings, out, cancel = project["settings"], work / "out", context.cancel
    context.progress(0, "Putting the chapters together")
    assembly = assemble(chapters, settings, root / "audio", root / "assets", work / "parts", cancel,
                        lambda f: context.progress(f * 0.2))
    book = settings.book
    name = safe_name(project["title"], "Audiobook")
    cover = artwork.cover(project, root, work / "cover.jpg", 1600)
    chapter_file = work / "chapters.txt"
    chapter_file.write_text(chapter_metadata(assembly), encoding="utf-8")
    tags = {"title": project["title"], "album": project["title"], "artist": project["author"],
            "album_artist": project["author"], "composer": book.narrator, "publisher": book.publisher,
            "date": book.year, "genre": book.genre, "comment": book.description, "copyright": book.copyright}
    # -xerror: stop on damaged input instead of quietly writing a shorter book.
    whole = ["-xerror", "-f", "concat", "-safe", "0", "-i", assembly.playlist]
    picture = ["-c:v", "copy", "-disposition:v:0", "attached_pic"]
    files: list[dict] = []
    rates = AUDIO_SIZES[settings.size]
    # FFmpeg's quick method is good enough above the smallest size, and twice as fast.
    coder = ["-c:a", "aac", "-aac_coder", "twoloop" if settings.size == "smallest" else "fast"]

    for step, kind in enumerate(wanted):
        base, share = 0.2 + 0.75 * step / len(wanted), 0.75 / len(wanted)
        context.progress(base, f"Making: {FORMATS[kind]}")

        def on_time(seconds):
            if not cancel.is_set():
                context.progress(base + share * min(1, seconds / max(1, assembly.duration)))

        if kind.startswith("chapters_"):
            suffix = kind.split("_")[1]
            folder = out / f"Chapters ({suffix.upper()})"
            folder.mkdir()
            tracks = assembly.tracks
            for number, track in enumerate(tracks, start=1):
                target = folder / f"{number:03d} {safe_name(track.title, 'Chapter')}.{suffix}"
                own = {**tags, "title": track.title, "track": f"{number}/{len(tracks)}"}
                if suffix == "mp3":  # always 192k, because audiobook stores refuse less
                    ffmpeg.run(["-i", track.path, "-i", cover, "-map", "0:a", "-map", "1:v", "-c:a", "libmp3lame",
                                "-b:a", "192k", "-id3v2_version", "3", *picture, *_tags(own), target], cancel=cancel)
                else:
                    ffmpeg.run(["-i", track.path, "-c:a", "pcm_s16le", *_tags(own), target], cancel=cancel)
                files.append({"path": target, "format": kind, "track": number, "title": track.title,
                              "duration": round(track.duration, 3)})
                context.progress(base + share * number / len(tracks))
            continue
        if kind == "m4b":
            target = out / f"{name}.m4b"
            ffmpeg.run([*whole, "-i", chapter_file, "-i", cover, "-map", "0:a", "-map", "2:v", "-map_metadata", "1",
                        "-map_chapters", "1", *coder, "-b:a", f"{rates['m4b']}k", *picture, *_tags(tags),
                        "-metadata", "media_type=2", "-movflags", "+faststart", "-f", "mp4", target],
                       cancel=cancel, on_time=on_time)
        elif kind == "mp3":
            target = out / f"{name}.mp3"
            ffmpeg.run([*whole, "-i", chapter_file, "-i", cover, "-map", "0:a", "-map", "2:v", "-map_metadata", "1",
                        "-map_chapters", "1", "-c:a", "libmp3lame", "-b:a", f"{rates['mp3']}k", "-id3v2_version", "3", *picture,
                        *_tags(tags), target], cancel=cancel, on_time=on_time)
        elif kind == "aac":
            target = out / f"{name}.aac"
            ffmpeg.run([*whole, "-map", "0:a", *coder, "-b:a", f"{rates['aac']}k", "-f", "adts", target],
                       cancel=cancel, on_time=on_time)
        else:
            target = out / f"{name}.wav"
            ffmpeg.run([*whole, "-map", "0:a", "-c:a", "pcm_s16le", "-rf64", "auto", target],
                       cancel=cancel, on_time=on_time)
        files.append({"path": target, "format": kind, "title": project["title"],
                      "duration": round(assembly.duration, 3)})

    shutil.copyfile(cover, out / "cover.jpg")
    context.progress(0.96, "Writing the file list")
    manifest = {
        "sonora": __version__, "created": now(), "title": project["title"], "author": project["author"],
        "language": project["language"], "book": book.model_dump(), "rights": settings.rights,
        "duration": round(assembly.duration, 3), "loudness": settings.audio.loudness,
        "chapters": [{"number": n, "title": t.title, "start": round(t.start, 3), "duration": round(t.duration, 3)}
                     for n, t in enumerate(assembly.tracks, start=1)],
        "files": [],
    }
    for entry in files:
        path = entry.pop("path")
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while chunk := handle.read(1 << 20):
                context.check()
                digest.update(chunk)
        manifest["files"].append({"name": path.relative_to(out).as_posix(), "bytes": path.stat().st_size,
                                  "sha256": digest.hexdigest(), **entry})
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    context.check()
    _swap_in(out, root / "exports" / "audio")
    return f"Exported {len(files)} file{'s' if len(files) != 1 else ''}"


def make_publish(storage: Storage):
    def publish(context: JobContext) -> str:
        project, chapters, root, work = _start(storage, context)
        out, cancel = work / "out", context.cancel
        try:
            context.progress(0, "Putting the chapters together")
            assembly = assemble(chapters, project["settings"], root / "audio", root / "assets", work / "parts", cancel,
                                lambda f: context.progress(f * 0.15))
            context.progress(0.15, "Drawing the cover and thumbnail")
            artwork.cover(project, root, out / "cover.jpg", 3000)
            painting = scene.current_painting(root) if project["settings"].publish.moving else None
            if painting:
                video.scene_thumbnail(project, painting, out / "thumbnail.jpg")
            else:
                artwork.thumbnail(project, root, out / "thumbnail.jpg")
            starts = [(track.title, track.start) for track in assembly.tracks]
            details = metadata.build(project, starts, assembly.duration)
            (out / "title.txt").write_text(details["title"], encoding="utf-8")
            (out / "description.txt").write_text(details["description"], encoding="utf-8")
            (out / "tags.txt").write_text(details["tags"], encoding="utf-8")
            (out / "chapters.txt").write_text(details["timestamps"], encoding="utf-8")
            (out / "metadata.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
            cues = subtitles.cues(assembly.tracks)
            if cues:
                (out / "subtitles.srt").write_text(subtitles.srt(cues), encoding="utf-8")
                (out / "subtitles.vtt").write_text(subtitles.vtt(cues), encoding="utf-8")
            if context.params.get("video", True):
                context.progress(0.2, "Making the video")

                def progress(part):
                    if not cancel.is_set():
                        context.progress(0.2 + 0.78 * part)

                video.make(project, root, assembly, work, out / "video.mp4", cancel, progress,
                           scene.current_loop(root) if painting else None)
            context.check()
            _swap_in(out, root / "exports" / "publish")
            return "The publishing kit is ready"
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return publish


__all__ = ["FORMATS", "make_export", "make_publish", "safe_name"]
