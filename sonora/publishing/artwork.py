"""Covers and thumbnails: the book's own cover, or a public-domain painting with the title on it."""

import functools
import hashlib
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat

ASSETS = Path(__file__).resolve().parent.parent / "assets"
PAINTINGS = {p["id"]: p for p in json.loads((ASSETS / "paintings" / "paintings.json").read_text(encoding="utf-8"))}
_TITLE = ASSETS / "fonts" / "PlayfairDisplay-SemiBold.ttf"
_SANS = ASSETS / "fonts" / "HankenGrotesk-SemiBold.ttf"
_LIGHT, _DARK = (255, 255, 255), (20, 35, 60)
_CREAM = (255, 249, 236)
# Used when the bundled fonts don't have the letters a title needs, such as Hindi or Japanese.
_FALLBACKS = [ASSETS / "fonts" / "Literata.ttf"] + [Path(p) for p in (
    r"C:\Windows\Fonts\Nirmala.ttc", r"C:\Windows\Fonts\Nirmala.ttf", r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\YuGothM.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\malgun.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]


@functools.lru_cache(maxsize=256)
def _covers(path: Path, letters: str) -> bool:
    try:
        font = ImageFont.truetype(str(path), 40)
    except OSError:
        return False
    missing = bytes(font.getmask("\U0010fffd"))
    return all(bytes(font.getmask(ch)) != missing for ch in letters)


def _font(text: str, preferred: Path, size: int):
    letters = "".join(sorted({ch for ch in text if ch.isalnum()}))
    path = next((p for p in (preferred, *_FALLBACKS) if _covers(p, letters)), preferred)
    return ImageFont.truetype(str(path), size)


def _fit(draw, text: str, path: Path, width: int, height: int, largest: int, smallest: int):
    """The largest size at which the text fits, wrapped so that lines are even."""
    words = text.split() or [text]
    size = largest
    while True:
        font = _font(text, path, size)
        lines, current = [], ""
        for word in words:
            trial = f"{current} {word}".strip()
            if current and draw.textlength(trial, font=font) > width:
                lines.append(current)
                current = word
            else:
                current = trial
        lines.append(current)
        step = size * 1.08
        fits = all(draw.textlength(line, font=font) <= width for line in lines) and step * len(lines) <= height
        if fits or size <= smallest:
            if not fits:
                lines = lines[: max(1, int(height // step))]
            return font, lines, step
        size = int(size * 0.93)


def pick_painting(taken: list[str]) -> str:
    """A painting for a new book, chosen from those on the fewest shelves so far."""
    fewest = min(taken.count(name) for name in PAINTINGS)
    return random.choice([name for name in PAINTINGS if taken.count(name) == fewest])


def painting_of(project: dict) -> str:
    chosen = project["settings"].painting
    if chosen in PAINTINGS:
        return chosen
    digest = hashlib.sha256(f"{project['title']}|{project['author']}".encode()).digest()
    return list(PAINTINGS)[int.from_bytes(digest[:4], "big") % len(PAINTINGS)]


def painting_file(name: str) -> Path:
    return ASSETS / "paintings" / f"{name}.jpg"


def _painting(name: str, width: int, height: int) -> Image.Image:
    with Image.open(painting_file(name)) as image:
        return ImageOps.fit(image.convert("RGB"), (width, height), Image.LANCZOS, centering=tuple(PAINTINGS[name]["focus"]))


def _own_file(project: dict, root: Path) -> Path | None:
    name = project["settings"].assets.get("cover")
    return root / "assets" / name if name else None


def _own_cover(project: dict, root: Path) -> Image.Image | None:
    path = _own_file(project, root)
    if not path:
        return None
    try:
        with Image.open(path) as image:
            return ImageOps.exif_transpose(image).convert("RGB")
    except OSError:
        return None


@functools.lru_cache(maxsize=512)
def _ratio(path: Path) -> float | None:
    try:
        with Image.open(path) as image:
            return image.width / image.height
    except OSError:
        return None


def look(project: dict, root: Path) -> dict:
    """What the interface needs to know to show the book as an object."""
    own = _own_file(project, root)
    ratio = _ratio(own) if own else None
    painting = painting_of(project)
    # The address changes with everything the picture depends on, so browsers can keep it for good.
    parts = [project["title"], project["author"], painting, own.name if own else ""]
    return {"painting": None if ratio else painting, "focus": PAINTINGS[painting]["focus"],
            "ratio": round(min(1.0, max(0.6, ratio)), 3) if ratio else 0.667,
            "version": hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]}


def _shade(image: Image.Image, colour: tuple, stops: list[tuple[float, float]], across: bool = False) -> Image.Image:
    """Lays a colour over the picture, stronger at some places than others. Stops are (position, strength)."""
    line = []
    for step in range(256):
        at = step / 255
        before = max((s for s in stops if s[0] <= at), key=lambda s: s[0])
        after = min((s for s in stops if s[0] >= at), key=lambda s: s[0])
        part = (at - before[0]) / (after[0] - before[0]) if after[0] > before[0] else 0
        line.append(int(255 * (before[1] + (after[1] - before[1]) * part)))
    mask = Image.new("L", (256, 1) if across else (1, 256))
    mask.putdata(line)
    return Image.composite(Image.new("RGB", image.size, colour), image, mask.resize(image.size, Image.BICUBIC))


def _titled(project: dict, width: int, height: int) -> Image.Image:
    """A painting with the title at the top and the author at the bottom."""
    image = _painting(painting_of(project), width, height)
    top = image.crop((0, 0, width, int(height * 0.35)))
    if ImageStat.Stat(top.convert("L")).mean[0] > 150:
        ink = _DARK
        image = _shade(image, _CREAM, [(0, 0.88), (0.34, 0.68), (0.6, 0), (0.78, 0), (1, 0.75)])
    else:
        ink = _LIGHT
        image = _shade(image, (0, 0, 0), [(0, 0.55), (0.34, 0.36), (0.62, 0), (0.75, 0), (1, 0.6)])
    draw = ImageDraw.Draw(image)
    margin = int(width * 0.09)
    room = width - margin * 2
    font, lines, step = _fit(draw, project["title"], _TITLE, room, int(height * 0.36), int(width * 0.155), int(width * 0.05))
    y = margin * 0.75
    for line in lines:
        draw.text((margin, y), line, font=font, fill=ink)
        y += step
    if project["author"]:
        font, lines, step = _fit(draw, project["author"], _SANS, room, int(height * 0.12), int(width * 0.062), int(width * 0.03))
        y = height - margin - step * len(lines)
        for line in lines:
            draw.text((margin, y), line, font=font, fill=ink)
            y += step
    return image


def cover_image(project: dict, root: Path, size: int) -> Image.Image:
    """The square cover that audiobook apps and stores expect."""
    own = _own_cover(project, root)
    if not own:
        return _titled(project, size, size)
    if own.width > own.height * 0.9:
        return ImageOps.fit(own, (size, size), Image.LANCZOS)
    # A tall book cover is shown whole, in front of a blurred copy of itself.
    small = ImageOps.fit(own, (48, 48), Image.LANCZOS).resize((size, size), Image.BICUBIC)
    back = Image.blend(small, Image.new("RGB", (size, size), (0, 0, 0)), 0.35)
    front = ImageOps.contain(own, (size, size), Image.LANCZOS)
    back.paste(front, ((size - front.width) // 2, 0))
    return back


def book_image(project: dict, root: Path, height: int) -> Image.Image:
    """The front of the book, in the book's own shape."""
    own = _own_cover(project, root)
    width = round(height * look(project, root)["ratio"])
    return ImageOps.fit(own, (width, height), Image.LANCZOS) if own else _titled(project, width, height)


def cover(project: dict, root: Path, target: Path, size: int) -> Path:
    cover_image(project, root, size).save(target, "JPEG", quality=90)
    return target


def wide_image(project: dict, root: Path, width: int, height: int, small: str) -> Image.Image:
    """A 16:9 picture: the title large on the left, the book on the right."""
    own = _own_cover(project, root)
    if own:
        image = ImageOps.fit(own, (64, 36), Image.LANCZOS).resize((width, height), Image.BICUBIC)
    else:
        image = _painting(painting_of(project), width, height)
    image = _shade(image, (13, 11, 9), [(0, 0.86), (0.45, 0.66), (1, 0.3)], across=True)
    front = book_image(project, root, int(height * 0.76))
    left = width - front.width - int(height * 0.15)
    top = (height - front.height) // 2
    pages = max(4, height // 60)
    draw = ImageDraw.Draw(image)
    draw.rectangle((left + front.width, top + pages // 2, left + front.width + pages, top + front.height), fill=(222, 210, 182))
    image.paste(front, (left, top))
    margin = int(height * 0.1)
    room = left - margin * 2
    font, lines, step = _fit(draw, project["title"], _TITLE, room, int(height * 0.55), int(height * 0.19), int(height * 0.05))
    foot, foot_lines, foot_step = _fit(draw, small, _SANS, room, int(height * 0.16), int(height * 0.056), int(height * 0.034))
    y = (height - step * len(lines) - foot_step * len(foot_lines) - height * 0.05) / 2
    for line in lines:
        draw.text((margin, y), line, font=font, fill=(245, 240, 230))
        y += step
    y += height * 0.05
    for line in foot_lines:
        draw.text((margin, y), line, font=foot, fill=(240, 178, 74))
        y += foot_step
    return image


def thumbnail(project: dict, root: Path, target: Path) -> Path:
    small = f"{project['author']}, full audiobook" if project["author"] else "Full audiobook"
    wide_image(project, root, 1280, 720, small).save(target, "JPEG", quality=88)
    return target
