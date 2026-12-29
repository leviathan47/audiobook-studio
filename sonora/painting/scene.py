"""The animation of one book: its scenes, its paintings, and the job that makes them.

Every painting gets its own folder and is kept, so painting again never loses one that was liked.
"""

import json
import random
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from ..errors import Conflict, NotFound, SonoraError
from ..publishing import video
from ..storage import Storage, new_id, now
from . import living, painter, reader, tools


def folder(root: Path) -> Path:
    return root / "scene"


def load(root: Path) -> dict:
    try:
        state = json.loads((folder(root) / "scene.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state = {"choices": [], "paintings": [], "shown": None, **state}
    state["paintings"] = [p for p in state["paintings"] if (folder(root) / p["id"] / "loop.mp4").is_file()]
    if state["shown"] not in [p["id"] for p in state["paintings"]]:
        state["shown"] = state["paintings"][-1]["id"] if state["paintings"] else None
    return state


def save(root: Path, state: dict) -> None:
    target = folder(root) / "scene.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    unfinished = target.with_suffix(".part")
    unfinished.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    unfinished.replace(target)


def show(root: Path, painting: str) -> dict:
    state = load(root)
    if painting not in [p["id"] for p in state["paintings"]]:
        raise NotFound("This painting doesn't exist any more.")
    state["shown"] = painting
    save(root, state)
    return state


def remove(root: Path, painting: str) -> dict:
    state = load(root)
    if painting not in [p["id"] for p in state["paintings"]]:
        raise NotFound("This painting doesn't exist any more.")
    state["paintings"] = [p for p in state["paintings"] if p["id"] != painting]
    save(root, state)
    shutil.rmtree(folder(root) / painting, ignore_errors=True)
    return load(root)


def file(root: Path, painting: str, name: str) -> Path:
    if painting not in [p["id"] for p in load(root)["paintings"]] or name not in ("painting.png", "preview.mp4"):
        raise NotFound("This painting doesn't exist any more.")
    return folder(root) / painting / name


def current_loop(root: Path) -> Path | None:
    """The loop that belongs in the video, if the book has one."""
    shown = load(root)["shown"]
    return folder(root) / shown / "loop.mp4" if shown else None


def current_painting(root: Path) -> Path | None:
    shown = load(root)["shown"]
    return folder(root) / shown / "painting.png" if shown else None


def make_animate(storage: Storage):
    def animate(context) -> str:
        config, cancel, params = storage.config, context.cancel, context.params
        project = storage.project(context.project_id)
        root = config.project_dir(project["id"])
        state = tools.status(config)
        if not state["possible"]:
            raise SonoraError("The painting tools only work in Windows for now.")
        start = 0.0
        if not state["ready"]:
            if not params.get("download"):
                raise Conflict("The painting tools have to be downloaded first.")
            context.progress(0, "Downloading the painting tools")
            tools.install(config, cancel, lambda part, message: context.progress(part * 0.5, message if _due(context, part) else None))
            start = 0.5
        span = 1 - start

        def step(low, high, message):
            context.progress(start + span * low, message)
            return lambda part: context.progress(start + span * (low + (high - low) * part))

        wish = dict(params.get("scene") or {})
        if not wish:
            report = step(0, 0.25, "Reading the book to choose a scene")
            choices = reader.choose(config, project["title"], project["author"], storage.chapters(project["id"]), cancel, report)
            if not choices:
                raise SonoraError("Sonora found no scene in this book. Describe one yourself.")
            now_state = load(root)
            save(root, {**now_state, "choices": choices})
            wish = choices[0]
        work = folder(root) / f".work-{context.job['id']}"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        try:
            title = wish.get("title") or "Your own scene"
            report = step(0.25, 0.7, f"Painting: {title}")
            said = [None]

            def painted(part, left):
                if left != said[0]:
                    said[0] = left
                    context.progress(start + span * (0.25 + 0.45 * part), f"Painting: {title}, about {left} min left" if left else None)
                else:
                    report(part)

            seed = random.randrange(1, 2**31)
            painter.paint(config, wish["description"], wish.get("figures"), seed, work / "painting.png", cancel, painted)
            report = step(0.7, 0.75, "Looking for things that can move")
            with Image.open(work / "painting.png") as image:
                picture = image.convert("RGB")
            parts = living.study(config, picture, wish["description"], cancel)
            context.check()
            np.savez_compressed(work / "parts.npz", **parts)
            report = step(0.75, 1, "Making it move")
            video.draw_loop(living.Loop(picture, parts, video.WIDTH, video.HEIGHT), work / "loop.mp4", work / "preview.mp4", cancel, report)
            context.check()
            painting = new_id()
            work.replace(folder(root) / painting)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        latest = load(root)
        latest["paintings"].append({"id": painting, "title": title, "chapter": wish.get("chapter", ""), "description": wish["description"],
                                    "figures": wish.get("figures"), "seed": seed, "created": now(),
                                    "moves": [name for name in parts if name != "depth"]})
        latest["shown"] = painting
        save(root, latest)
        return "The animation is ready"
    return animate


def _due(context, part: float) -> bool:
    """Whether the words need updating too: every half percent is enough for the eye and spares the disk."""
    last = getattr(context, "_said", -1.0)
    if part - last >= 0.005 or part < last:
        context._said = part
        return True
    return False
