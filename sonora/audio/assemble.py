"""Putting finished chapters together into one book, with music, ambience and gaps."""

import re
from dataclasses import dataclass
from pathlib import Path

from ..errors import Conflict
from ..settings import ProjectSettings
from . import ffmpeg
from .render import RATE, master


@dataclass
class Track:
    title: str
    path: Path
    start: float  # seconds from the start of the book
    duration: float
    marks: list
    chapter: bool = True


@dataclass
class Assembly:
    tracks: list[Track]
    playlist: Path
    duration: float

    @property
    def chapters(self) -> list[Track]:
        return [track for track in self.tracks if track.chapter]


def _length(path: Path, cancel) -> float:
    """Exact length, counted in samples."""
    log = ffmpeg.run(["-i", path, "-af", "astats=measure_perchannel=none", "-f", "null", "-"], cancel=cancel)
    return int(re.findall(r"Number of samples: (\d+)", log)[-1]) / RATE


def _quote(path: Path) -> str:
    return "file '" + path.resolve().as_posix().replace("'", "'\\''") + "'"


def assemble(chapters: list[dict], settings: ProjectSettings, audio_dir: Path, asset_dir: Path, work: Path,
             cancel, progress) -> Assembly:
    """Prepare every piece in `work` and list them in playing order. `progress` receives 0 to 1."""
    if not chapters:
        raise Conflict("There are no narrated chapters to export yet.")
    work.mkdir(parents=True, exist_ok=True)
    tracks: list[Track] = []
    lines: list[str] = []
    clock = 0.0

    def add(title: str, path: Path, marks=(), chapter=True):
        nonlocal clock
        length = _length(path, cancel)
        tracks.append(Track(title, path, clock, length, list(marks), chapter))
        lines.append(_quote(path))
        clock += length

    def music(slot: str, title: str):
        if slot in settings.assets:
            source = work / f"{slot}.src.flac"
            ffmpeg.run(["-i", asset_dir / settings.assets[slot], "-map", "0:a:0", "-ac", "1", "-ar", RATE,
                        "-sample_fmt", "s16", source], cancel=cancel)
            master(source, work / f"{slot}.flac", settings.audio.loudness, cancel)
            add(title, work / f"{slot}.flac", chapter=False)

    gap = None
    if settings.audio.chapter_gap > 0:
        gap = work / "gap.flac"
        ffmpeg.run(["-f", "lavfi", "-i", f"anullsrc=r={RATE}:cl=mono", "-t", settings.audio.chapter_gap,
                    "-sample_fmt", "s16", gap], cancel=cancel)

    def pause():
        nonlocal clock
        if gap:
            lines.append(_quote(gap))
            clock += round(settings.audio.chapter_gap * RATE) / RATE

    music("intro", "Intro")
    if tracks:
        pause()
    for index, chapter in enumerate(chapters):
        source = audio_dir / chapter["render"]["file"]
        if source.suffix != ".flac":  # narrated with the first version of Sonora
            ffmpeg.run(["-i", source, "-map", "0:a:0", "-ac", "1", "-ar", RATE, "-sample_fmt", "s16",
                        work / f"old-{index:04d}.flac"], cancel=cancel)
            source = work / f"old-{index:04d}.flac"
        if "ambience" in settings.assets:
            mixed = work / f"chapter-{index:04d}.flac"
            fade = max(0.0, chapter["render"]["duration"] - 2)
            ffmpeg.run(["-i", source, "-stream_loop", "-1", "-i", asset_dir / settings.assets["ambience"],
                        "-filter_complex",
                        f"[1:a:0]aformat=sample_rates={RATE}:channel_layouts=mono,volume={settings.audio.ambience_db}dB,"
                        f"afade=t=in:d=2,afade=t=out:st={fade:.2f}:d=2[bed];"
                        "[0:a][bed]amix=inputs=2:duration=first:normalize=0[out]",
                        "-map", "[out]", "-ar", RATE, "-ac", "1", "-sample_fmt", "s16", mixed], cancel=cancel)
            source = mixed
        if index:
            pause()
        add(chapter["title"], source, chapter["render"].get("marks", []))
        progress((index + 1) / len(chapters))
    if "outro" in settings.assets:
        pause()
        music("outro", "Outro")

    playlist = work / "playlist.txt"
    playlist.write_text("\n".join(lines), encoding="utf-8")
    return Assembly(tracks, playlist, clock)
