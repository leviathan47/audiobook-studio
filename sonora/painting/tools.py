"""The programs and models that paint, and fetching them when the person asks for it.

They are kept outside Sonora's own folder, so a newer copy of Sonora finds them again. Every file is pinned and checked.
All of them may be used for work that earns money: the programs are MIT, the models Apache 2.0.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from ..config import Config
from ..errors import Cancelled, SonoraError

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_HUB = "https://huggingface.co"
_GITHUB = "https://github.com"


@dataclass(frozen=True)
class Download:
    name: str  # what it is saved as; a program's zip is unpacked into a folder of this name
    label: str
    url: str
    sha256: str
    bytes: int = 0
    program: str = ""  # the file inside the zip that is started


PROGRAMS = (
    Download("painter-1352", "the painting program",
             f"{_GITHUB}/leejet/stable-diffusion.cpp/releases/download/master-1352-400a530/sd-master-400a530-bin-win-vulkan-x64.zip",
             "8deed846e8ca3d3aff009f64bbde37b23719b9484e8fd091382640bfecce694a", 30_000_000, "sd-cli.exe"),
    Download("reader-13171", "the reading program",
             f"{_GITHUB}/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-vulkan-x64.zip",
             "71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd", 50_000_000, "llama-server.exe"),
)
MODELS = (
    Download("segment.onnx", "the finder",
             f"{_HUB}/Xenova/clipseg-rd64-refined/resolve/924dc94f85f58739f353f94258b33bc47eae4862/onnx/model_quantized.onnx",
             "049010b152839f339d6115e668d560860d0031f7b750b24828c07167ba68812a", 139_115_836),
    Download("segment-words.json", "the finder's words",
             f"{_HUB}/Xenova/clipseg-rd64-refined/resolve/924dc94f85f58739f353f94258b33bc47eae4862/tokenizer.json",
             "342739d4a4b111d4b1bda83a96f5c518e1b162cc597252ac89ded17681791d31", 2_224_080),
    Download("depth.onnx", "the depth finder",
             f"{_HUB}/onnx-community/depth-anything-v2-small/resolve/4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model.onnx",
             "afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c", 99_060_839),
    Download("colours.safetensors", "the painter's colours",
             f"{_HUB}/Tongyi-MAI/Z-Image-Turbo/resolve/f332072aa78be7aecdf3ee76d5c247082da564a6/vae/diffusion_pytorch_model.safetensors",
             "f5b59a26851551b67ae1fe58d32e76486e1e812def4696a4bea97f16604d40a3", 167_666_902),
    Download("reader.gguf", "the reader",
             f"{_HUB}/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
             "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597", 2_497_281_120),
    Download("painter.gguf", "the painter",
             f"{_HUB}/leejet/Z-Image-Turbo-GGUF/resolve/c61c0e422dc8b541b7548cf33a4ef8302b0f8085/z_image_turbo-Q4_0.gguf",
             "2bc57986874c84f7ec6d02d9d7070a53b0029954a0e38a6e1342eb91095572f5", 3_683_370_944),
)


def _own(program: Download) -> Path | None:
    """A program the person built or installed themselves, for macOS, Linux and testing."""
    value = os.environ.get({"sd-cli.exe": "SONORA_PAINTER", "llama-server.exe": "SONORA_READER"}[program.program])
    return Path(value) if value and Path(value).is_file() else None


def program(config: Config, which: Download) -> Path | None:
    own = _own(which)
    if own:
        return own
    folder = config.painting_dir / which.name
    return next(iter(sorted(folder.rglob(which.program))), None) if folder.is_dir() else None


def painter(config: Config) -> Path | None:
    return program(config, PROGRAMS[0])


def reader(config: Config) -> Path | None:
    return program(config, PROGRAMS[1])


def model(config: Config, name: str) -> Path:
    return config.painting_dir / name


def _missing(config: Config) -> list[Download]:
    return [p for p in PROGRAMS if program(config, p) is None] + \
           [m for m in MODELS if not model(config, m.name).is_file()]


def status(config: Config) -> dict:
    missing = _missing(config)
    possible = sys.platform == "win32" or all(_own(p) for p in PROGRAMS)
    waiting = sum(m.bytes - _part(config, m).stat().st_size if _part(config, m).is_file() else m.bytes for m in missing)
    folder = config.painting_dir
    while not folder.exists():
        folder = folder.parent
    return {"possible": possible, "ready": not missing, "bytes": max(0, waiting), "folder": str(config.painting_dir),
            "free_bytes": shutil.disk_usage(folder).free}


def _part(config: Config, item: Download) -> Path:
    return config.painting_dir / f"{item.name}.part"


def _fetch(item: Download, part: Path, cancel, received) -> None:
    """Downloads to a .part file, carrying on where an earlier try stopped."""
    tries = 0
    while True:
        have = part.stat().st_size if part.is_file() else 0
        request = urllib.request.Request(item.url, headers={"User-Agent": "Sonora", **({"Range": f"bytes={have}-"} if have else {})})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                again = response.status == 206
                with part.open("ab" if again else "wb") as target:
                    if not again:
                        have = 0
                    while chunk := response.read(1 << 20):
                        if cancel.is_set():
                            raise Cancelled
                        target.write(chunk)
                        have += len(chunk)
                        tries = 0
                        received(have)
                expected = int(response.headers.get("Content-Length") or 0)
                if expected and response.length:  # the connection closed early
                    raise ConnectionError("the download stopped early")
            return
        except urllib.error.HTTPError as error:
            if error.code == 416:  # nothing left to fetch
                return
            problem = f"the website answered {error.code}"
        except OSError as error:
            if getattr(error, "errno", None) == 28:
                raise SonoraError("The disk is full. Free some space and try again.", status=507) from error
            problem = "the connection was lost"
        tries += 1
        if tries > 5:
            raise SonoraError(f"Couldn't download {item.label}: {problem}. Try again, and Sonora carries on where it stopped.", status=502)
        if cancel.wait(min(30, 2 ** tries)):
            raise Cancelled


def _checked(path: Path, sha256: str, cancel) -> bool:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 22):
            if cancel.is_set():
                raise Cancelled
            digest.update(chunk)
    return digest.hexdigest() == sha256


def install(config: Config, cancel, progress, only: tuple[Download, ...] | None = None) -> None:
    """Fetches what is missing. `progress` receives a number from 0 to 1 and what is happening."""
    missing = [item for item in (only or _missing(config)) if only or item in _missing(config)]
    if not missing:
        return
    config.painting_dir.mkdir(parents=True, exist_ok=True)
    total = sum(item.bytes for item in missing)
    free = shutil.disk_usage(config.painting_dir).free
    if free < total * 1.1:
        raise SonoraError(f"The painting tools need {total * 1.1 / 1e9:.0f} GB of free disk space, and there is {free / 1e9:.0f} GB.", status=507)
    done, began, first = 0, time.monotonic(), None
    for item in missing:
        part = _part(config, item)

        def received(have, done=done, item=item):
            nonlocal first
            so_far = done + min(have, item.bytes)
            first = so_far if first is None else first
            speed = (so_far - first) / max(1, time.monotonic() - began)
            left = f", about {max(1, round((total - so_far) / speed / 60))} min left" if speed > 1e4 and so_far - first > 2e7 else ""
            progress(so_far / total, f"Downloading the painting tools: {so_far / 1e9:.1f} of {total / 1e9:.1f} GB{left}")

        for attempt in (1, 2):
            _fetch(item, part, cancel, received)
            if _checked(part, item.sha256, cancel):
                break
            part.unlink()
            if attempt == 2:
                raise SonoraError(f"The download of {item.label} was damaged twice. Check the internet connection and try again.", status=502)
        if item.program:
            _unpack(config, item, part)
        else:
            part.replace(model(config, item.name))
        done += item.bytes


def _unpack(config: Config, item: Download, archive: Path) -> None:
    folder = config.painting_dir / item.name
    fresh = config.painting_dir / f"{item.name}.new"
    shutil.rmtree(fresh, ignore_errors=True)
    with zipfile.ZipFile(archive) as bundle:
        root = fresh.resolve()
        if any(not (root / name).resolve().is_relative_to(root) for name in bundle.namelist()):
            raise SonoraError(f"The download of {item.label} isn't what it should be.", status=502)
        bundle.extractall(fresh)
    if not any(fresh.rglob(item.program)):
        raise SonoraError(f"The download of {item.label} isn't what it should be.", status=502)
    shutil.rmtree(folder, ignore_errors=True)
    fresh.replace(folder)
    archive.unlink()


def explain(name: str, code: int, log: str) -> str:
    """What to tell the person when one of the programs stops."""
    if code & 0xFFFFFFFF == 0xC0000135 or "VCRUNTIME" in log.upper():
        return (f"{name} needs a part of Windows that is missing. Install it from "
                "https://aka.ms/vs/17/release/vc_redist.x64.exe and try again.")
    if any(word in log.lower() for word in ("out of memory", "outofdevicememory", "failed to allocate", "bad_alloc", "devicelost")):
        return f"{name} ran out of memory. Close other programs, especially games and browser tabs, and try again."
    last = next((line.strip() for line in reversed(log.splitlines()) if line.strip()), "no message")
    return f"{name} stopped: {last[-240:]}"


def _check() -> int:
    """`python -m sonora.painting.tools` fetches only the two programs and checks that they start."""
    import threading
    from ..config import load_config
    config = load_config()
    install(config, threading.Event(), lambda part, message: None, PROGRAMS)
    for path, needed in ((painter(config), PAINTER_OPTIONS), (reader(config), READER_OPTIONS)):
        result = subprocess.run([str(path), "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=120, creationflags=_FLAGS)
        text = result.stdout + result.stderr
        lost = [option for option in needed if option not in text]
        print(path.name, "code", result.returncode, "missing options:", lost or "none")
        if lost:
            print(text[-3000:])
            return 1
    return 0


PAINTER_OPTIONS = ("--diffusion-model", "--llm", "--vae", "--offload-to-cpu", "--clip-on-cpu", "--diffusion-fa", "--vae-tiling",
                   "--cfg-scale", "--steps", "--seed", "--output")
READER_OPTIONS = ("--model", "--ctx-size", "--port", "--host", "--jinja")

if __name__ == "__main__":
    sys.exit(_check())
