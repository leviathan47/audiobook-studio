"""Subtitle files built from the exact times each sentence was spoken."""

LINE = 42
CUE = LINE * 2


def _wrap(text: str) -> str:
    if len(text) <= LINE:
        return text
    spaces = [i for i, ch in enumerate(text) if ch == " "]
    if not spaces:
        return text
    cut = min(spaces, key=lambda i: abs(i - len(text) / 2))
    return text[:cut] + "\n" + text[cut + 1:]


def _pieces(text: str) -> list[str]:
    pieces, current = [], ""
    for word in text.split():
        if current and len(current) + len(word) + 1 > CUE:
            pieces.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    return pieces + [current] if current else pieces


def cues(tracks) -> list[tuple[float, float, str]]:
    result = []
    for track in tracks:
        for start, end, text in track.marks:
            pieces = _pieces(text)
            total = sum(map(len, pieces)) or 1
            clock = start
            for piece in pieces:
                length = (end - start) * len(piece) / total
                result.append((track.start + clock, track.start + clock + length, _wrap(piece)))
                clock += length
    # A cue must never overlap the next one.
    return [(start, min(end, result[i + 1][0]) if i + 1 < len(result) else end, text)
            for i, (start, end, text) in enumerate(result)]


def _time(seconds: float, separator: str) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{separator}{ms % 1000:03d}"


def srt(items) -> str:
    return "\n".join(f"{n}\n{_time(a, ',')} --> {_time(b, ',')}\n{text}\n" for n, (a, b, text) in enumerate(items, 1))


def vtt(items) -> str:
    def safe(text):
        return text.replace("&", "&amp;").replace("<", "&lt;")
    return "WEBVTT\n\n" + "\n".join(f"{_time(a, '.')} --> {_time(b, '.')}\n{safe(text)}\n" for a, b, text in items)
