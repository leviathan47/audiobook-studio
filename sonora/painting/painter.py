"""Paints a scene from its description."""

import re
import subprocess
import threading
import time
from pathlib import Path

from PIL import Image

from ..config import Config
from ..errors import Cancelled, SonoraError
from . import tools

STEPS = 8  # what this model is made for
STYLE = ("Classic storybook oil painting, rich warm colours, soft glowing light, fine brushwork, deep shadows, wide view. "
         "No letters, no words, no frame.")


def prompt(description: str, figures: int | None) -> str:
    count = {1: "Only this one figure is in the picture, and nobody else.",
             2: "Only these two figures are in the picture, and nobody else.",
             3: "Only these three figures are in the picture, and nobody else.",
             4: "Only these four figures are in the picture, and nobody else."}.get(figures or 0, "")
    return " ".join(f"A wide scene. {description.strip()} {count} {STYLE}".split())


def paint(config: Config, description: str, figures: int | None, seed: int, target: Path, cancel: threading.Event,
          progress, size: tuple[int, int] = (1024, 576)) -> None:
    """`progress` receives a number from 0 to 1 and, once it can be guessed, the minutes left."""
    program = tools.painter(config)
    unfinished = target.with_name("unfinished.png")
    unfinished.unlink(missing_ok=True)
    # The weights wait in ordinary memory and visit the graphics card in turn, which is what lets a 4 GB card do this.
    command = [str(program), "--diffusion-model", str(tools.model(config, "painter.gguf")),
               "--llm", str(tools.model(config, "reader.gguf")), "--vae", str(tools.model(config, "colours.safetensors")),
               "--prompt", prompt(description, figures), "--width", str(size[0]), "--height", str(size[1]),
               "--steps", str(STEPS), "--cfg-scale", "1.0", "--seed", str(seed), "--output", str(unfinished),
               "--offload-to-cpu", "--clip-on-cpu", "--diffusion-fa", "--vae-tiling"]
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               cwd=program.parent, creationflags=tools._FLAGS)
    log = bytearray()

    def listen():
        # The progress line is rewritten in place, so it is read in pieces and not line by line.
        while piece := process.stdout.read1(4096):
            log.extend(piece)

    threading.Thread(target=listen, daemon=True).start()
    began = first = None
    try:
        while process.poll() is None:
            if cancel.wait(0.5):
                raise Cancelled
            steps = re.findall(rb"(\d+)/(\d+) - ", bytes(log[-600:]))
            done = next((int(a) for a, b in reversed(steps) if int(b) == STEPS), 0)
            if done and first is None:
                first, began = done, time.monotonic()
            left = None
            if first is not None and done > first:
                left = max(1, round((time.monotonic() - began) / (done - first) * (STEPS - done + 0.5) / 60))
            progress(0.05 + 0.85 * done / STEPS, left)
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
    text = log.decode("utf-8", errors="replace")
    if process.returncode != 0 or not unfinished.is_file():
        raise SonoraError(tools.explain("The painting program", process.returncode, text), status=500)
    with Image.open(unfinished) as image:
        picture = image.convert("RGB")
    if max(high - low for low, high in picture.getextrema()) < 12:  # some graphics drivers return one flat colour
        raise SonoraError("The painting came out empty. Update the graphics driver from nvidia.com, and paint again.", status=500)
    picture.save(unfinished)
    unfinished.replace(target)
