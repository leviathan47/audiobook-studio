"""Finding and running FFmpeg."""

import functools
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from ..errors import Cancelled, SonoraError

_WINDOWS_PLACES = (
    r"C:\ffmpeg\bin\ffmpeg.exe",
    r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
    r"C:\Program Files\Softdeluxe\Free Download Manager\ffmpeg.exe",
)
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find() -> str | None:
    places = [os.environ.get("SONORA_FFMPEG"), shutil.which("ffmpeg")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        places.append(str(Path(local) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"))
    return next((str(place) for place in (*places, *_WINDOWS_PLACES) if place and Path(place).is_file()), None) or _bundled()


@functools.lru_cache(maxsize=1)
def _bundled() -> str | None:
    """The copy that is installed together with Sonora, so that nobody has to install FFmpeg."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return None


@functools.lru_cache(maxsize=4)
def _encoders(path: str) -> frozenset[str]:
    result = subprocess.run([path, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30,
                            encoding="utf-8", errors="replace", creationflags=_FLAGS)
    return frozenset(re.findall(r"^ [VAS][\w.]{5} (\S+)", result.stdout, re.M))


def status() -> dict:
    path = find()
    if path is None:
        return {"ready": False, "path": None, "missing": [],
                "reason": "FFmpeg isn't installed. In Windows, run: winget install Gyan.FFmpeg, then restart Sonora."}
    missing = [name for name in ("libmp3lame", "aac", "flac", "libx264") if name not in _encoders(path)]
    reason = f"This copy of FFmpeg can't make some formats ({', '.join(missing)})." if missing else ""
    return {"ready": not missing, "path": path, "missing": missing, "reason": reason}


def run(args: list[str], *, stdin: bytes | None = None, binary: bool = False,
        cancel: threading.Event | None = None, on_time=None):
    """Run FFmpeg. Returns stdout bytes when `binary`, otherwise its log text.

    `on_time` receives the seconds processed so far. Setting `cancel` stops the process.
    """
    path = find()
    if path is None:
        raise SonoraError(status()["reason"], status=503)
    command = [path, "-hide_banner", "-nostdin", "-y"]
    if on_time:
        command += ["-progress", "pipe:1", "-nostats"]
    command += [str(arg) for arg in args]
    process = subprocess.Popen(command, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_FLAGS)
    finished = threading.Event()

    def stop_on_cancel():
        while not finished.wait(0.2):
            if cancel.is_set():
                process.kill()
                return

    if cancel:
        threading.Thread(target=stop_on_cancel, daemon=True).start()
    try:
        if on_time:
            errors: list[bytes] = []
            reader = threading.Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
            reader.start()
            for line in process.stdout:
                match = re.match(rb"out_time_us=(\d+)", line)
                if match:
                    on_time(int(match.group(1)) / 1_000_000)
            process.wait()
            reader.join()
            output, log = b"", b"".join(errors)
        else:
            output, log = process.communicate(stdin)
    finally:
        finished.set()
        if process.poll() is None:
            process.kill()
            process.wait()
    if cancel and cancel.is_set():
        raise Cancelled
    text = log.decode("utf-8", errors="replace")
    if process.returncode != 0:
        if "No space left" in text:
            raise SonoraError("The disk is full. Free some space and try again.", status=507)
        last = next((line for line in reversed(text.splitlines()) if line.strip()), "unknown error")
        raise SonoraError(f"FFmpeg couldn't process the audio: {last[:300]}", status=500)
    return output if binary else text
