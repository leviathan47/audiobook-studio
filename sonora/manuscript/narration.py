"""Planning a narration: which words are spoken, by whom, and with what pauses."""

import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass

from ..settings import ChapterSettings, ProjectSettings
from .clean import is_junk

MAX_SEGMENT = 1200
RENDER_VERSION = 1

_ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc", "e.g", "i.e", "no", "vol", "fig",
                  "gen", "col", "capt", "lt", "sgt", "rev", "hon", "messrs", "mme", "mlle", "ph.d", "a.m", "p.m",
                  "inc", "ltd", "co", "dept", "approx", "ch", "pp", "ed"}
_END = re.compile(r"([.!?…।॥。！？]+[\"'”’)\]]*)(\s+|(?<=[。！？])|$)")
_TAG = re.compile(r"^\[([^\]\n]{1,80})\]\s*")
_QUOTE = re.compile(r"“[^”]*(?:”|$)|\"[^\"]*(?:\"|$)")
_SAID = (r"(?:said|says|asked|asks|replied|cried|shouted|whispered|answered|exclaimed|muttered|murmured|called|"
         r"continued|added|returned|remarked|demanded|observed|began|sighed|laughed|snapped|growled|inquired|"
         r"screamed|yelled|agreed|insisted|repeated|explained|declared)")
_NAME = r"((?:Mr\.|Mrs\.|Ms\.|Miss|Dr\.|Sir|Lady|Lord|Captain|Aunt|Uncle)?\s?[A-Z][\w'’-]+(?:\s[A-Z][\w'’-]+)?)"
_AFTER = re.compile(rf"^\s*(?:{_SAID}\s+(?:the\s+)?{_NAME}|{_NAME}\s+{_SAID}\b)")
_BEFORE = re.compile(rf"(?:{_NAME}\s+{_SAID}|{_SAID}\s+(?:the\s+)?{_NAME})[^.!?“”\"]*[,:]?\s*$")
_NOT_NAMES = {"He", "She", "They", "It", "I", "We", "You", "The", "And", "But", "Then", "There", "This", "That",
              "What", "Who", "His", "Her", "So", "As", "When", "At", "No", "Yes"}


@dataclass(frozen=True)
class Segment:
    text: str
    voice: str
    rate: int
    pitch: int
    pause: float


def sentences(text: str) -> list[str]:
    """Split into sentences without breaking at "Mr." or initials."""
    result, start = [], 0
    for match in _END.finditer(text):
        before = text[start:match.start()].split()
        word = before[-1].lstrip("(\"'“‘") if before else ""
        after = text[match.end():match.end() + 1]
        if match.group(1).startswith(".") and not match.group(1).startswith(".."):
            if word.lower() in _ABBREVIATIONS and after and not (word.lower() == "etc" and after.isupper()):
                continue
            if len(word) == 1 and word.isupper() and word != "I" and after:
                continue
        if after.islower():
            continue
        result.append(text[start:match.end()].strip())
        start = match.end()
    if text[start:].strip():
        result.append(text[start:].strip())
    return result


def split_long(text: str, limit: int = MAX_SEGMENT) -> list[str]:
    """Pieces no longer than the limit, cut at sentences, then commas, then words."""
    if len(text) <= limit:
        return [text]
    pieces, current = [], ""
    for sentence in sentences(text):
        while len(sentence) > limit:
            cut = max(sentence.rfind(mark, limit // 2, limit) for mark in (", ", "; ", ": ", " — "))
            cut = cut + 1 if cut > 0 else sentence.rfind(" ", limit // 2, limit)
            cut = cut if cut > 0 else limit
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if current and len(current) + len(sentence) + 1 > limit:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


def _speaker(paragraph: str, start: int, end: int) -> str | None:
    for match in (_AFTER.match(paragraph[end:]), _BEFORE.search(paragraph[:start])):
        if match:
            name = (match.group(1) or match.group(2)).strip()
            if name not in _NOT_NAMES:
                return name
    return None


def suggest_cast(texts: list[str]) -> list[dict]:
    """Names that the text says are speaking, most frequent first."""
    counts = Counter()
    for text in texts:
        for paragraph in text.split("\n\n"):
            for match in _QUOTE.finditer(paragraph):
                name = _speaker(paragraph, *match.span())
                if name:
                    counts[name] += 1
    return [{"name": name, "lines": count} for name, count in counts.most_common(20) if count >= 2]


def _voiced_pieces(paragraph: str, cast: dict[str, object]) -> list[tuple[str, object | None]]:
    """Split a paragraph into (text, cast member or None for the narrator)."""
    tag = _TAG.match(paragraph)
    tagged = cast.get(tag.group(1).strip().lower()) if tag else None
    if tagged:
        paragraph = paragraph[tag.end():]
    if not cast:
        return [(paragraph, None)]

    def find(name):
        name = name.lower()
        if name in cast:
            return cast[name]
        matches = [member for key, member in cast.items() if name in key.split() or key in name.split()]
        return matches[0] if len(matches) == 1 else None

    quotes = list(_QUOTE.finditer(paragraph))
    if tagged and not quotes:
        return [(paragraph, tagged)]
    speaker = tagged
    if speaker is None:
        for match in quotes:
            name = _speaker(paragraph, *match.span())
            if name:
                speaker = find(name)
                break
    if speaker is None:
        return [(paragraph, None)]
    pieces, position = [], 0
    for match in quotes:
        if not is_junk(paragraph[position:match.start()]):
            pieces.append((paragraph[position:match.start()].strip(), None))
        pieces.append((match.group().strip(), speaker))
        position = match.end()
    if not is_junk(paragraph[position:]):
        pieces.append((paragraph[position:].strip(" ,"), None))
    return pieces


def _pronounce(text: str, settings: ProjectSettings) -> str:
    rules = {rule.find.lower(): rule.say for rule in settings.pronunciations}
    if not rules:
        return text
    pattern = "|".join(re.escape(find) for find in sorted(rules, key=len, reverse=True))
    return re.sub(rf"(?<!\w)(?:{pattern})(?!\w)", lambda m: rules[m.group().lower()], text, flags=re.I)


def plan_chapter(title: str, text: str, book: ProjectSettings, chapter: ChapterSettings,
                 kind: str = "chapter") -> list[Segment]:
    base = book.narration
    voice = chapter.voice or base.voice
    rate = base.rate if chapter.rate is None else chapter.rate
    pitch = base.pitch if chapter.pitch is None else chapter.pitch
    cast = {member.name.strip().lower(): member for member in book.cast}
    segments: list[Segment] = []

    def add(words: str, member, pause: float):
        words = " ".join(_pronounce(words, book).split())
        if is_junk(words):
            return
        parts = split_long(words)
        for index, part in enumerate(parts):
            wait = pause if index == len(parts) - 1 else 0.2
            if member:
                segments.append(Segment(part, member.voice, member.rate, member.pitch, wait))
            else:
                segments.append(Segment(part, voice, rate, pitch, wait))

    if base.speak_titles and title.strip() and kind != "credits":
        add(title.strip(), None, book.audio.title_pause)
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if is_junk(paragraph):  # a scene break
            if segments:
                last = segments[-1]
                segments[-1] = Segment(last.text, last.voice, last.rate, last.pitch,
                                       max(last.pause, book.audio.scene_pause))
            continue
        pieces = _voiced_pieces(paragraph, cast)
        for index, (words, member) in enumerate(pieces):
            add(words, member, book.audio.paragraph_pause if index == len(pieces) - 1 else 0.12)
    return segments


def plan_hash(segments: list[Segment], loudness: str) -> str:
    # Chapters with several voices are balanced since version 2. The others sound the same as before.
    version = RENDER_VERSION if len({s.voice for s in segments}) < 2 else 2
    content = json.dumps([version, loudness, [asdict(s) for s in segments]], ensure_ascii=False)
    return hashlib.sha256(content.encode()).hexdigest()[:20]
