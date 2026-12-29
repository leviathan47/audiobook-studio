"""Makes a painting move: finds lamps, leaves, water and living things in it, and rocks, lights and drifts them.

Every movement repeats a whole number of times in one loop, so the last frame leads straight into the first.
"""

import math
import re
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageFilter

from ..config import Config
from . import tools

FPS, SECONDS = 24, 20
FRAMES = FPS * SECONDS
TURN = 2 * math.pi

# What to look for, how sure the finder must be, how it moves and by how much. The last part is a word that must be in the
# description, for things that are easily mistaken.
_THINGS = (
    ("a glowing lantern or lamp", 0.55, "glow", 1.0, ""),
    ("a candle flame", 0.6, "glow", 0.8, r"candle"),
    ("a fire", 0.5, "glow", 1.3, r"fire|flame|hearth|torch|burn"),
    ("leaves on tree branches", 0.4, "sway", 7.0, ""),
    ("flowers", 0.55, "sway", 6.0, ""),
    ("grass", 0.5, "sway", 3.0, ""),
    ("a flag or a curtain", 0.55, "sway", 9.0, r"flag|curtain|banner|sail"),
    ("water", 0.5, "ripple", 6.0, r"water|sea|ocean|lake|river|stream|pool|pond|rain|harbou?r|wave|canal|flood"),
    ("clouds in the sky", 0.5, "drift", 90.0, ""),
    ("a person or an animal", 0.35, "breathe", 1.6, ""),
    ("a teacup or a teapot", 0.45, "steam", 1.0, r"tea|coffee|soup|steam|kettle|cauldron|stew"),
)


def _grown(values: np.ndarray, width: int, height: int) -> np.ndarray:
    return np.asarray(Image.fromarray(values.astype(np.float32)).resize((width, height), Image.BICUBIC))


def _soft(values: np.ndarray, radius: float) -> np.ndarray:
    """A wide blur, worked out on a smaller copy. Values from 0 to 1."""
    height, width = values.shape
    small = max(1, int(radius / 3))
    image = Image.fromarray((np.clip(values, 0, 1) * 255).astype(np.uint8)).resize((width // small, height // small), Image.BOX)
    return np.asarray(image.filter(ImageFilter.GaussianBlur(radius / small)).resize((width, height), Image.BICUBIC), np.float32) / 255


def _clouds(rng, width: int, height: int, across: int, down: int) -> np.ndarray:
    """Smooth random shapes from 0 to 1 that repeat at every edge."""
    total = np.zeros((height, width), np.float32)
    for octave, weight in ((1, 1.0), (2, 0.55), (4, 0.3)):
        grid = np.tile(rng.random((down * octave, across * octave), np.float32), (3, 3))
        total += np.asarray(Image.fromarray(grid).resize((width * 3, height * 3), Image.BICUBIC))[height:2 * height, width:2 * width] * weight
    total -= total.min()
    return total / total.max()


def _session(config: Config, name: str):
    import onnxruntime
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3
    return onnxruntime.InferenceSession(str(tools.model(config, name)), options, providers=["CPUExecutionProvider"])


def _pixels(image: Image.Image, size: tuple[int, int]) -> np.ndarray:
    values = np.asarray(image.resize(size, Image.BICUBIC), np.float32) / 255
    values = (values - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    return values.transpose(2, 0, 1)[None]


def depth(config: Config, image: Image.Image) -> np.ndarray:
    """How near everything is, from 0 (far) to 1 (near)."""
    values = _session(config, "depth.onnx").run(None, {"pixel_values": _pixels(image, (924, 518))})[0][0]
    return ((values - values.min()) / max(1e-6, float(values.max() - values.min()))).astype(np.float32)


def find(config: Config, image: Image.Image, things: list[str], cancel: threading.Event) -> list[np.ndarray]:
    """Where each thing is: a picture for each, from 0 (not here) to 1 (surely here)."""
    from tokenizers import Tokenizer
    words = Tokenizer.from_file(str(tools.model(config, "segment-words.json")))
    words = words.compile() if hasattr(words, "compile") else words  # tokenizers 1.0 moved `encode`
    session = _session(config, "segment.onnx")
    width, height = image.size
    lefts = [round(i * (width - height) / 2) for i in range(3)] if width > height else [0]
    near = np.minimum(1, np.minimum(np.arange(height) + 1, height - np.arange(height)) / (height / 7)).astype(np.float32)
    views = [_pixels(image, (352, 352))] + [_pixels(image.crop((x, 0, x + height, height)), (352, 352)) for x in lefts]
    found = []
    for thing in things:
        ids = np.array([words.encode(thing).ids], np.int64)

        def look(view, ids=ids):
            if cancel.is_set():
                return np.zeros((352, 352), np.float32)
            score = session.run(None, {"input_ids": ids, "attention_mask": np.ones_like(ids), "pixel_values": view})[0]
            return 1 / (1 + np.exp(-score.reshape(352, 352)))

        whole = _grown(look(views[0]), width, height)
        parts, weight = np.zeros((height, width), np.float32), np.full((height, width), 1e-6, np.float32)
        for left, view in zip(lefts, views[1:]):
            parts[:, left:left + height] += _grown(look(view), height, height) * near
            weight[:, left:left + height] += near
        found.append(np.clip(0.35 * whole + 0.65 * parts / weight, 0, 1).astype(np.float32))
    return found


def study(config: Config, image: Image.Image, description: str, cancel: threading.Event) -> dict:
    """Everything the loop needs to know about the painting, small enough to keep."""
    wanted = [thing for thing in _THINGS if not thing[4] or re.search(rf"\b({thing[4]})", description, re.I)]
    masks = find(config, image, [thing[0] for thing in wanted], cancel)
    parts = {"depth": depth(config, image)}
    for (name, sure, _, _, _), mask in zip(wanted, masks):
        if float(np.percentile(mask, 99.8)) >= sure:
            parts[name] = (np.clip(mask, 0, 1) * 255).astype(np.uint8)
    return parts


def _peaks(mask: np.ndarray, sure: float, apart: int, most: int) -> list[tuple[int, int]]:
    left, result = mask.copy(), []
    rows, columns = np.ogrid[:mask.shape[0], :mask.shape[1]]
    while len(result) < most:
        y, x = divmod(int(left.argmax()), mask.shape[1])
        if left[y, x] < sure:
            break
        result.append((x, y))
        left[(columns - x) ** 2 + (rows - y) ** 2 < apart ** 2] = 0
    return result


def _flicker(t: float, seed: float) -> float:
    return 0.5 * math.sin(3 * TURN * t + seed) + 0.3 * math.sin(7 * TURN * t + seed * 2.3) + 0.2 * math.sin(17 * TURN * t + seed * 4.1)


def _spark(radius: float) -> np.ndarray:
    size = max(2, math.ceil(radius * 2.5))
    line = np.arange(-size, size + 1, dtype=np.float32)
    return np.exp(-(line[:, None] ** 2 + line[None] ** 2) / (2 * (radius * 0.8) ** 2))[..., None] * np.array([255, 205, 120], np.float32)


class Loop:
    """Draws the frames of one loop. `frame(i)` may be called from several threads."""

    ZOOM = 0.966  # a little larger than the frame, so that its edges stay hidden while the view moves

    def __init__(self, image: Image.Image, parts: dict, width: int, height: int):
        self.width, self.height, self.scale = width, height, height / 1080
        rng = np.random.default_rng(3)
        picture = image.convert("RGB").resize((width, height), Image.LANCZOS)
        picture = picture.filter(ImageFilter.UnsharpMask(2.2 * self.scale, 60, 2))
        base = np.asarray(picture, np.float32) / 255
        y, x = np.mgrid[0:1:height * 1j, 0:1:width * 1j].astype(np.float32)
        base *= (1 - 0.4 * np.clip(np.hypot((x - 0.5) * 1.1, (y - 0.48) * 1.2) - 0.42, 0, 1))[..., None]
        # Kept at three times the size: picking the nearest dot is then fine enough for slow movement.
        big = Image.fromarray((base * 255).astype(np.uint8)).resize((width * 3, height * 3), Image.BICUBIC).convert("RGBA")
        self.big = np.asarray(big).view(np.uint32).reshape(height * 3, width * 3)
        self.column = np.broadcast_to(np.arange(width, dtype=np.float32), (height, width))
        self.row = np.broadcast_to(np.arange(height, dtype=np.float32)[:, None], (height, width))
        self.near = _soft(_grown(parts["depth"], width, height), 14 * self.scale) - 0.45
        self.camera = 30 * self.scale
        shapes = _clouds(rng, width, height, 5, 3)
        self.sway, self.breathe, self.ripple, self.glow, self.steam = [], [], [], [], []
        self.drift = np.zeros((height, width), np.float32)
        solid = np.zeros((height, width), np.float32)  # what clouds must not drag along
        for name, sure, kind, size, _ in _THINGS:
            if name not in parts:
                continue
            mask = _grown(parts[name], width, height) / 255
            mask = np.clip(mask / max(0.35, float(np.percentile(mask, 99.5))), 0, 1)
            if kind == "steam":
                for px, py in _peaks(mask, 0.7, int(130 * self.scale), 6):
                    # Steam starts at the rim: go up from the middle until the cup ends.
                    while py > height * 0.1 and mask[py, px] > 0.5:
                        py -= 3
                    self.steam.append((px, py, 0.85 * size, int(rng.integers(0, 999))))
                continue
            if kind == "glow":
                bright = np.clip(mask * 1.4 - 0.2, 0, 1) * np.clip(base.max(axis=2) * 2 - 0.7, 0, 1)
                share = _clouds(rng, width, height, 7, 4)
                for part in range(3):  # neighbouring lamps don't flicker together
                    here = bright * np.clip(1 - np.abs(share * 3 - (part + 0.5)), 0, 1)
                    self.glow.append(((_soft(here, 7 * self.scale) * 0.33 + _soft(here * 1.3, 70 * self.scale) * 0.75) * size, part * 2.1 + 1))
                continue
            field = _soft(np.clip(mask * 1.5 - 0.25, 0, 1), 16 * self.scale)
            if kind == "drift":
                self.drift = field * size * self.scale
                continue
            solid = np.maximum(solid, field)
            {"sway": self.sway, "breathe": self.breathe, "ripple": self.ripple}[kind].append(
                (field * size * self.scale, (shapes * 3 + x * 4 + y * (24 if kind == "ripple" else 2)).astype(np.float32)))
        self.drift *= 1 - np.clip(solid * 1.5, 0, 1)
        self.flows = float(self.drift.max()) > 3
        self.offset = shapes
        self.wisp = np.clip(_clouds(rng, 256, 512, 3, 5) * 1.7 - 0.55, 0, 1)
        self.veil = np.clip(_clouds(rng, 256, 512, 2, 4) * 1.7 - 0.45, 0, 1)
        self.motes = [(rng.random(), rng.random(), _spark((1.5 + 3.2 * rng.random() ** 3) * self.scale), int(rng.integers(1, 3)),
                       int(rng.integers(2, 6)), rng.random()) for _ in range(40)]

    def _pick(self, x, y) -> np.ndarray:
        x = np.clip(x * 3 + 1, 0, self.width * 3 - 1).astype(np.int32)
        y = np.clip(y * 3 + 1, 0, self.height * 3 - 1).astype(np.int32)
        return self.big[y, x].view(np.uint8).reshape(self.height, self.width, 4)[..., :3].astype(np.float32)

    def frame(self, index: int) -> np.ndarray:
        t = (index % FRAMES) / FRAMES
        a = TURN * t
        side, lift = self.camera * math.sin(a), self.camera * 0.35 * math.sin(2 * a)
        x = (self.column - self.width / 2) * self.ZOOM + self.width / 2 + self.near * side
        y = (self.row - self.height / 2) * self.ZOOM + self.height / 2 + self.near * lift
        for field, phase in self.sway:
            x += field * np.sin(phase * 2 + np.float32(3 * a))
            y += field * 0.35 * np.sin(phase * 3 + np.float32(4 * a))
        for field, phase in self.ripple:
            x += field * np.sin(phase * 2 + np.float32(5 * a))
            y += field * 0.4 * np.sin(phase * 1.3 + np.float32(6 * a))
        for field, phase in self.breathe:
            y += field * np.sin(phase * 0.5 + np.float32(5 * a))
        if self.flows:
            # Two copies flow along, half a turn apart. Each fades out before it jumps back to its start.
            phase = (t + self.offset) % 1
            other = (phase + 0.5) % 1
            weight = (1 - np.abs(2 * phase - 1))[..., None]
            frame = self._pick(x - self.drift * (phase - 0.5), y) * weight + self._pick(x - self.drift * (other - 0.5), y) * (1 - weight)
        else:
            frame = self._pick(x, y)
        for field, seed in self.glow:
            power = _flicker(t, seed)
            frame *= (1 + field * 0.55 * power)[..., None]
            frame += (field * (20 + 26 * power))[..., None] * np.array([1, 0.62, 0.26], np.float32)
        for spot in self.steam:
            self._steam(frame, t, side, lift, *spot)
        for px, py, sprite, turns, blink, start in self.motes:
            light = max(0.0, math.sin(TURN * (blink * t + start * 5))) * 0.55
            q = TURN * (turns * t + start)
            self._add(frame, sprite, (px + 0.02 * math.sin(q)) * self.width, (0.1 + 0.85 * py + 0.03 * math.cos(q)) * self.height, light)
        return np.clip(frame, 0, 255).astype(np.uint8)

    def _add(self, frame, sprite, x, y, strength) -> None:
        h, w = sprite.shape[:2]
        left, top = round(x) - w // 2, round(y) - h // 2
        x0, y0, x1, y1 = max(0, left), max(0, top), min(self.width, left + w), min(self.height, top + h)
        if strength > 0.02 and x0 < x1 and y0 < y1:
            frame[y0:y1, x0:x1] += sprite[y0 - top:y1 - top, x0 - left:x1 - left] * strength

    def _steam(self, frame, t, side, lift, x, y, size, seed) -> None:
        near = self.near[min(self.height - 1, y), min(self.width - 1, x)]
        # The picture is drawn slightly larger than it is, so the cup has moved outwards too.
        x = (x - near * side - self.width / 2) / self.ZOOM + self.width / 2
        y = (y - near * lift - self.height / 2) / self.ZOOM + self.height / 2
        h = int(self.height * 0.2 * size)
        w = int(h * 0.62)
        up = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        across = np.linspace(-1, 1, w, dtype=np.float32)[None]
        bend = 0.34 * up * np.sin(TURN * (2 * t + seed * 0.13) - up * 4.2) + 0.14 * up * np.sin(TURN * 3 * t + seed - up * 8)
        shape = np.exp(-((across - bend) / (0.13 + 0.42 * up)) ** 2) * np.minimum(1, up * 9) * (1 - up) ** 1.25
        column, row = np.arange(w) * 150 // w, np.arange(h) * 230 // h
        one = self.wisp[(row[:, None] - int(4 * 512 * t) + seed) % 512, (column[None] + seed) % 256]
        two = self.veil[(row[:, None] - int(2 * 512 * t) + seed * 3) % 512, (column[None] + seed * 7) % 256]
        cover = (shape * (0.25 + one * 0.9) * (0.35 + two * 0.9))[::-1] * 1.05
        top, left = int(y) - h, int(x) - w // 2
        y0, x0, y1, x1 = max(0, top), max(0, left), min(self.height, top + h), min(self.width, left + w)
        if y0 < y1 and x0 < x1:
            part = frame[y0:y1, x0:x1]
            part += (np.array([255, 240, 218], np.float32) - part) * np.clip(cover[y0 - top:y1 - top, x0 - left:x1 - left, None], 0, 0.8)


def frames(loop: Loop, cancel: threading.Event | None = None, workers: int = 3):
    """All frames in order, drawn on several threads and never more than a few in memory."""
    with ThreadPoolExecutor(workers) as pool:
        waiting: deque = deque()
        for index in range(FRAMES):
            if cancel and cancel.is_set():
                break
            waiting.append(pool.submit(loop.frame, index))
            if len(waiting) > workers + 2:
                yield waiting.popleft().result()
        while waiting and not (cancel and cancel.is_set()):
            yield waiting.popleft().result()
