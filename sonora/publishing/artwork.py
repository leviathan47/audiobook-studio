"""Original covers and thumbnails, drawn here from the book's title. No outside images are used."""

import functools
import hashlib
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_TITLE = FONTS / "Literata.ttf"
_SANS = FONTS / "InstrumentSans.ttf"
# Used when the bundled fonts don't have the letters a title needs, such as Hindi or Japanese.
_FALLBACKS = [Path(p) for p in (
    r"C:\Windows\Fonts\Nirmala.ttc", r"C:\Windows\Fonts\Nirmala.ttf", r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\YuGothM.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\malgun.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]
# (background, rings, title, highlight). The interface dresses each book's pages in the same colours.
_PALETTES = [("#1E3AD7", "#6E85F7", "#FFFFFF", "#FFC83D"), ("#7A1230", "#BC4767", "#FFF1EC", "#FFA27A"),
             ("#0B4F3C", "#36937A", "#F1FBEF", "#FFC04D"), ("#FF7A2F", "#FFB184", "#2A0F02", "#5A1400"),
             ("#4B1D6B", "#8C55B5", "#FBF1FF", "#FFB347"), ("#FFB3CB", "#EE7BA4", "#3D0720", "#9E0C34"),
             ("#005F6D", "#3AA3B0", "#EEFCFC", "#FFD25E"), ("#16213D", "#50639A", "#F3F5FC", "#FF8A75"),
             ("#F6C12C", "#D4960A", "#2A1D00", "#852800"), ("#A9D4F5", "#67A7DA", "#0B2545", "#A01F10")]


@functools.lru_cache(maxsize=256)
def _covers(path: Path, letters: str) -> bool:
    try:
        font = ImageFont.truetype(str(path), 40)
    except OSError:
        return False
    missing = bytes(font.getmask("\U0010fffd"))
    return all(bytes(font.getmask(ch)) != missing for ch in letters)


def _font(text: str, preferred: Path, size: int, weight: int):
    letters = "".join(sorted({ch for ch in text if ch.isalnum()}))
    path = next((p for p in (preferred, *_FALLBACKS) if _covers(p, letters)), preferred)
    font = ImageFont.truetype(str(path), size)
    if path in (_TITLE, _SANS):
        axes = font.get_variation_axes()
        values = []
        for axis in axes:
            name = axis["name"].decode() if isinstance(axis["name"], bytes) else axis["name"]
            wanted = weight if "eight" in name else (72 if "ptical" in name else axis["default"])
            values.append(max(axis["minimum"], min(axis["maximum"], wanted)))
        font.set_variation_by_axes(values)
    return font


def _fit(draw, text: str, path: Path, weight: int, width: int, height: int, largest: int, smallest: int):
    """The largest size at which the text fits, wrapped so that lines are even."""
    words = text.split() or [text]
    size = largest
    while True:
        font = _font(text, path, size, weight)
        lines, current = [], ""
        for word in words:
            trial = f"{current} {word}".strip()
            if current and draw.textlength(trial, font=font) > width:
                lines.append(current)
                current = word
            else:
                current = trial
        lines.append(current)
        step = size * 1.12
        fits = all(draw.textlength(line, font=font) <= width for line in lines) and step * len(lines) <= height
        if fits or size <= smallest:
            if not fits:
                lines = lines[: max(1, int(height // step))]
            return font, lines, step
        size = int(size * 0.93)


def _seed(project: dict) -> random.Random:
    return random.Random(hashlib.sha256(f"{project['title']}|{project['author']}".encode()).digest())


def _waves(pick: random.Random) -> list[tuple[int, float, float]]:
    return [(pick.randint(2, 9), pick.uniform(0, math.tau), pick.uniform(0.2, 1)) for _ in range(5)]


def look(project: dict) -> dict:
    """The colours and ring shape of a book's cover, for the interface."""
    pick = _seed(project)
    room, ring, text, spark = pick.choice(_PALETTES)
    return {"room": room, "ring": ring, "text": text, "spark": spark, "waves": _waves(pick)}


def _background(project: dict, width: int, height: int, centre: tuple[float, float], reach: float,
                accented: bool = True):
    """Rings of sound whose wobble comes from the title, so every book gets its own."""
    pick = _seed(project)
    palette = pick.choice(_PALETTES)
    scale = 2
    image = Image.new("RGB", (width * scale, height * scale), palette[0])
    draw = ImageDraw.Draw(image)
    waves = _waves(pick)
    rings = 17
    cx, cy = centre[0] * width * scale, centre[1] * height * scale
    accent = pick.randint(5, 11) if accented else -1
    for ring in range(rings):
        radius = reach * width * scale * (0.09 + 0.91 * ring / rings)
        swell = math.sin(ring / rings * math.pi) * 0.17
        points = []
        for step in range(361):
            angle = math.radians(step)
            wobble = sum(math.sin(angle * n + phase + ring * 0.21) * strength for n, phase, strength in waves) / 5
            r = radius * (1 + swell * wobble)
            points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
        colour = palette[3] if ring == accent else palette[1]
        draw.line(points, fill=colour, width=int(width * scale * (0.0085 if ring == accent else 0.0045)), joint="curve")
    return image.resize((width, height), Image.LANCZOS), palette


def _own_cover(project: dict, root: Path) -> Image.Image | None:
    name = project["settings"].assets.get("cover")
    if not name:
        return None
    try:
        with Image.open(root / "assets" / name) as image:
            return ImageOps.exif_transpose(image).convert("RGB")
    except OSError:
        return None


def cover_image(project: dict, root: Path, size: int) -> Image.Image:
    own = _own_cover(project, root)
    if own:
        return ImageOps.fit(own, (size, size), Image.LANCZOS)
    image, palette = _background(project, size, size, (0.68, 0.70), 0.62)
    draw = ImageDraw.Draw(image)
    margin = size * 0.08
    font, lines, step = _fit(draw, project["title"], _TITLE, 650, int(size * 0.84), int(size * 0.5),
                             int(size * 0.15), int(size * 0.04))
    y = margin * 0.8
    for line in lines:
        draw.text((margin, y), line, font=font, fill=palette[2], stroke_width=int(size * 0.004), stroke_fill=palette[0])
        y += step
    if project["author"]:
        font, lines, step = _fit(draw, project["author"], _SANS, 600, int(size * 0.84), int(size * 0.12),
                                 int(size * 0.048), int(size * 0.025))
        y = size - margin - step * len(lines)
        for line in lines:
            draw.text((margin, y), line, font=font, fill=palette[2], stroke_width=int(size * 0.007),
                      stroke_fill=palette[0])
            y += step
    return image


def cover(project: dict, root: Path, target: Path, size: int) -> Path:
    cover_image(project, root, size).save(target, "JPEG", quality=90)
    return target


def wide_image(project: dict, root: Path, width: int, height: int, small: str) -> Image.Image:
    """A 16:9 picture: the title large on the left, the cover on the right."""
    pick = _seed(project)
    palette = pick.choice(_PALETTES)
    image, _ = _background(project, width, height, (0.0, 1.0), 0.75, accented=False)
    shade = Image.new("RGB", image.size, palette[0])
    image = Image.blend(image, shade, 0.55)
    side = int(height * 0.72)
    left = width - side - int(height * 0.14)
    image.paste(cover_image(project, root, side), (left, (height - side) // 2))
    draw = ImageDraw.Draw(image)
    margin = int(height * 0.12)
    room = left - margin * 2 + int(margin * 0.3)
    font, lines, step = _fit(draw, project["title"], _TITLE, 700, room, int(height * 0.5), int(height * 0.17),
                             int(height * 0.05))
    foot, foot_lines, foot_step = _fit(draw, small, _SANS, 600, room, int(height * 0.16), int(height * 0.062),
                                       int(height * 0.034))
    y = (height - step * len(lines) - foot_step * len(foot_lines) - height * 0.05) / 2
    for line in lines:
        draw.text((margin, y), line, font=font, fill=palette[2])
        y += step
    y += height * 0.05
    for line in foot_lines:
        draw.text((margin, y), line, font=foot, fill=palette[3])
        y += foot_step
    return image


def thumbnail(project: dict, root: Path, target: Path) -> Path:
    small = f"{project['author']}, full audiobook" if project["author"] else "Full audiobook"
    wide_image(project, root, 1280, 720, small).save(target, "JPEG", quality=88)
    return target
