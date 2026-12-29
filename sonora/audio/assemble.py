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
    """Prepare every piece in `work` and list them in playing order. `progress` receives 0 to 1.

    The pieces are WAV on purpose. Joining FLAC files whose block sizes differ makes FFmpeg drop audio
    while still reporting success.
    """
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
            source, levelled = work / f"{slot}.src.wav", work / f"{slot}.flac"
            ffmpeg.run(["-i", asset_dir / settings.assets[slot], "-map", "0:a:0", "-ac", "1", "-ar", RATE,
                        "-sample_fmt", "s16", source], cancel=cancel)
            master(source, levelled, settings.audio.loudness, cancel)
            ffmpeg.run(["-i", levelled, work / f"{slot}.wav"], cancel=cancel)
            add(title, work / f"{slot}.wav", chapter=False)

    gap = None
    if settings.audio.chapter_gap > 0:
        gap = work / "gap.wav"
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
        piece = work / f"chapter-{index:04d}.wav"
        shape = ["-ar", RATE, "-ac", "1", "-c:a", "pcm_s16le", piece]
        if "ambience" in settings.assets:
            fade = max(0.0, chapter["render"]["duration"] - 2)
            ffmpeg.run(["-i", source, "-stream_loop", "-1", "-i", asset_dir / settings.assets["ambience"],
                        "-filter_complex",
                        f"[0:a:0]aformat=sample_rates={RATE}:channel_layouts=mono[voice];"
                        f"[1:a:0]aformat=sample_rates={RATE}:channel_layouts=mono,volume={settings.audio.ambience_db}dB,"
                        f"afade=t=in:d=2,afade=t=out:st={fade:.2f}:d=2[bed];"
                        "[voice][bed]amix=inputs=2:duration=first:normalize=0[out]",
                        "-map", "[out]", *shape], cancel=cancel)
        else:
            ffmpeg.run(["-i", source, "-map", "0:a:0", *shape], cancel=cancel)
        if index:
            pause()
        add(chapter["title"], piece, chapter["render"].get("marks", []))
        progress((index + 1) / len(chapters))
    if "outro" in settings.assets:
        pause()
        music("outro", "Outro")

    playlist = work / "playlist.txt"
    playlist.write_text("\n".join(lines), encoding="utf-8")
    return Assembly(tracks, playlist, clock)
