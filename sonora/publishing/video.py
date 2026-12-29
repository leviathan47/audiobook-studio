"""A 1080p video for the whole book: its own looping animation, or a still picture with a title card for each chapter.

The animation is cut into pieces of one loop each. Pieces without a title are all the same file, so they are encoded once
and repeated, and a ten-hour book takes little longer than a short one.
"""

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from ..audio import ffmpeg
from ..audio.assemble import Assembly
from ..errors import Cancelled, SonoraError
from .artwork import _SANS, _TITLE, _fit, wide_image

WIDTH, HEIGHT = 1920, 1080
STILL_FPS = 2  # a still picture only changes between chapters, so a low rate keeps files small and fast to make
STILL_LOOP = STILL_FPS * 60  # one complete picture a minute; more of them only make the file larger
FPS, LOOP_SECONDS = 24, 20
LOOP = FPS * LOOP_SECONDS
TITLE_SECONDS = 9
SIZES = {  # sound; quality and highest rate of a moving picture; quality of a still one
    "best": {"sound": "128k", "moving": (23, 3000), "still": 20},
    "small": {"sound": "96k", "moving": (28, 1200), "still": 27},
    "smallest": {"sound": "64k", "moving": (32, 600), "still": 32},
}
_COLOUR = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def make(project: dict, root: Path, assembly: Assembly, work: Path, target: Path, cancel, progress, loop: Path | None = None) -> None:
    """`progress` receives a number from 0 to 1. `loop` is the book's own animation."""
    size = SIZES[project["settings"].size]
    if loop:
        share = 0.5
        playlist = _moving(project, loop, assembly, work, cancel, lambda part: progress(part * share))
    else:
        share = 0.2
        playlist = _stills(project, root, assembly, work, size["still"], cancel, lambda part: progress(part * share))

    def on_time(seconds):
        progress(share + (1 - share) * min(1, seconds / max(1, assembly.duration)))

    ffmpeg.run(["-xerror", "-f", "concat", "-safe", "0", "-i", playlist, "-f", "concat", "-safe", "0",
                "-i", assembly.playlist, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
                "-aac_coder", "fast", "-b:a", size["sound"],
                "-ar", "48000", "-t", f"{assembly.duration:.3f}", "-movflags", "+faststart", target],
               cancel=cancel, on_time=on_time)


def _stills(project, root, assembly, work, quality: int, cancel, progress) -> Path:
    """One card for each chapter, repeated for as long as the chapter lasts.

    Each card is encoded for a few seconds and then only repeated. Letting FFmpeg stretch a picture over a whole
    chapter makes it keep every frame in memory, which took 14 GB for chapters of 12 minutes.
    """
    cards = work / "cards"
    cards.mkdir()
    lines, tracks, first = ["ffconcat version 1.0"], assembly.tracks, 0
    for index, track in enumerate(tracks):
        card = cards / f"{index:04d}.png"
        wide_image(project, root, WIDTH, HEIGHT, track.title).save(card)
        final = index + 1 == len(tracks)
        last = round(assembly.duration * STILL_FPS) + 1 if final else round(tracks[index + 1].start * STILL_FPS)
        whole, rest = divmod(max(0, last - first), STILL_LOOP)
        first = max(first, last)
        for count, times in ((STILL_LOOP, whole), (rest, 1)):
            if count and times:
                piece = cards / f"{index:04d}-{count}.mp4"
                ffmpeg.run(["-loop", "1", "-framerate", str(STILL_FPS), "-i", card, "-frames:v", str(count),
                            "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "fast",
                            "-tune", "stillimage", "-crf", str(quality), "-g", str(STILL_LOOP), "-flags", "+cgop", *_COLOUR,
                            "-video_track_timescale", "12288", piece], cancel=cancel)
                lines += [f"file '{piece.name}'", f"duration {count / STILL_FPS:.6f}"] * times
        progress((index + 1) / len(tracks))
    playlist = cards / "cards.txt"
    playlist.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return playlist


def draw_loop(loop, target: Path, small: Path, cancel, progress) -> None:
    """Draws every frame of the animation once: the full picture, and a small copy to look at in Sonora."""
    from ..painting import living
    found = ffmpeg.status()
    if found["path"] is None:
        raise SonoraError(found["reason"], status=503)
    command = [found["path"], "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{loop.width}x{loop.height}", "-r", str(FPS), "-i", "pipe:0", "-filter_complex",
               "[0]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,split[a][b];[b]scale=960:-2[c]",
               "-map", "[a]", "-c:v", "libx264", "-preset", "fast", "-crf", "13", "-g", str(FPS), *_COLOUR, str(target),
               "-map", "[c]", "-c:v", "libx264", "-preset", "fast", "-crf", "22", *_COLOUR, "-movflags", "+faststart", str(small)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for number, frame in enumerate(living.frames(loop, cancel), start=1):
            process.stdin.write(frame.tobytes())
            if number % 12 == 0:
                progress(number / LOOP)
        process.stdin.close()
        problem = process.stderr.read().decode("utf-8", errors="replace")
        process.wait()
    except OSError:  # FFmpeg closed the pipe
        problem = process.stderr.read().decode("utf-8", errors="replace") or "it stopped early"
        process.wait()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stderr.close()
    if cancel.is_set():
        raise Cancelled
    if process.returncode:
        if "No space left" in problem:
            raise SonoraError("The disk is full. Free some space and try again.", status=507)
        raise SonoraError(f"FFmpeg couldn't make the animation: {problem.strip()[-300:]}", status=500)


def _pieces(assembly: Assembly) -> list[tuple[int, list[tuple[int, float]]]]:
    """The length in frames of every piece, and which chapter titles are seen in it, from when."""
    total = round(assembly.duration * FPS) + 1  # the sound decides where the video ends
    result = []
    for first in range(0, total, LOOP):
        titles = []
        for index, track in enumerate(assembly.tracks):
            begins = round(track.start * FPS)
            if begins < first + LOOP and begins + TITLE_SECONDS * FPS > first:
                titles.append((index, (begins - first) / FPS))
        result.append((min(LOOP, total - first), titles))
    return result


def _moving(project, loop: Path, assembly: Assembly, work: Path, cancel, progress) -> Path:
    folder = work / "scene"
    folder.mkdir()
    pieces = _pieces(assembly)
    different = 1 + sum(bool(titles) for _, titles in pieces)
    lines, done, plain = ["ffconcat version 1.0"], 0, {}
    for number, (count, titles) in enumerate(pieces):
        piece = plain.get(count) if not titles else None
        if piece is None:
            piece = folder / f"{number:05d}.mp4"
            _encode(project, loop, assembly, titles, count, piece, cancel)
            if not titles:
                plain[count] = piece
            done += 1
            progress(min(1, done / different))
        lines += [f"file '{piece.name}'", f"duration {count / FPS:.6f}"]
    playlist = folder / "scene.txt"
    playlist.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return playlist


def _encode(project, loop: Path, assembly: Assembly, titles, count: int, target: Path, cancel) -> None:
    quality, highest = SIZES[project["settings"].size]["moving"]
    inputs, steps, last = ["-i", loop], ["[0:v]setpts=PTS-STARTPTS[v0]"], "v0"
    for order, (index, at) in enumerate(titles, start=1):
        card = target.with_name(f"title-{index:05d}.png")
        if not card.is_file():
            title_card(project, assembly.tracks[index].title, WIDTH, HEIGHT).save(card)
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(TITLE_SECONDS), "-i", card]
        skip = max(0.0, -at)  # a title that began in the piece before this one
        steps.append(f"[{order}:v]format=rgba,fade=in:st=0.5:d=1.2:alpha=1,fade=out:st={TITLE_SECONDS - 2}:d=1.8:alpha=1,"
                     f"trim=start={skip:.4f},setpts=PTS-STARTPTS+{max(0.0, at):.4f}/TB,"
                     f"scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[c{order}]")
        steps.append(f"[{last}][c{order}]overlay=eof_action=pass:format=yuv420[v{order}]")
        last = f"v{order}"
    ffmpeg.run([*inputs, "-filter_complex", ";".join(steps), "-map", f"[{last}]", "-frames:v", str(count), "-c:v", "libx264",
                "-preset", "veryfast", "-crf", str(quality), "-maxrate", f"{highest}k", "-bufsize", f"{highest * 3}k", "-bf", "2", "-g", str(FPS * 5),
                "-flags", "+cgop", "-r", str(FPS), "-video_track_timescale", "12288", *_COLOUR, target], cancel=cancel)


def title_card(project: dict, chapter: str, width: int, height: int) -> Image.Image:
    """The title of the book and the chapter, over a soft shadow at the bottom of the picture."""
    image = Image.new("RGBA", (width, height), (8, 7, 6, 0))
    draw = ImageDraw.Draw(image)
    top = int(height * 0.5)
    for y in range(top, height):
        draw.line((0, y, width, y), fill=(8, 7, 6, int(210 * ((y - top) / (height - top)) ** 1.1)))
    margin, room = int(width * 0.05), int(width * 0.82)
    same = chapter.strip().lower() == project["title"].strip().lower()
    small = (project["author"] if same else chapter) or " "
    foot, foot_lines, foot_step = _fit(draw, small, _SANS, room, int(height * 0.09), int(height * 0.038), int(height * 0.028))
    font, lines, step = _fit(draw, project["title"], _TITLE, room, int(height * 0.24), int(height * 0.09), int(height * 0.045))
    y = height * 0.93 - foot_step * len(foot_lines) - height * 0.025 - step * len(lines)
    for line in lines:
        draw.text((margin, y), line, font=font, fill=(245, 240, 230, 255))
        y += step
    y += height * 0.025
    for line in foot_lines:
        draw.text((margin, y), line, font=foot, fill=(240, 178, 74, 255))
        y += foot_step
    return image


def scene_thumbnail(project: dict, painting: Path, target: Path) -> None:
    """The painting with the title on it."""
    with Image.open(painting) as image:
        picture = image.convert("RGBA").resize((1280, 720), Image.LANCZOS)
    small = f"{project['author']}, full audiobook" if project["author"] else "Full audiobook"
    Image.alpha_composite(picture, title_card(project, small, 1280, 720)).convert("RGB").save(target, "JPEG", quality=88)
