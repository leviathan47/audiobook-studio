"""A 1080p video with a title card for each chapter."""

from pathlib import Path

from ..audio import ffmpeg
from ..audio.assemble import Assembly
from .artwork import wide_image

FPS = 2  # the picture only changes between chapters, so a low rate keeps files small and fast to make


def make(project: dict, root: Path, assembly: Assembly, work: Path, target: Path, cancel, on_time) -> None:
    cards = work / "cards"
    cards.mkdir()
    lines = []
    tracks = assembly.tracks
    for index, track in enumerate(tracks):
        card = cards / f"{index:04d}.png"
        wide_image(project, root, 1920, 1080, track.title).save(card)
        end = tracks[index + 1].start if index + 1 < len(tracks) else assembly.duration
        lines += [f"file '{card.name}'", f"duration {end - track.start:.3f}"]
    lines.append(f"file '{card.name}'")  # FFmpeg needs the last picture repeated
    playlist = cards / "cards.txt"
    playlist.write_text("\n".join(lines), encoding="utf-8")
    ffmpeg.run(["-xerror", "-f", "concat", "-safe", "0", "-i", playlist, "-f", "concat", "-safe", "0", "-i", assembly.playlist,
                "-map", "0:v", "-map", "1:a", "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "fast",
                "-tune", "stillimage", "-crf", "20", "-g", str(FPS * 10), "-c:a", "aac", "-b:a", "192k",
                "-ar", "48000", "-t", f"{assembly.duration:.3f}", "-movflags", "+faststart", target],
               cancel=cancel, on_time=on_time)
