"""Recognising chapter headings in plain lines of text."""

import re

_WORDS = ("one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
          "seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|first|second|third|fourth|fifth|last")
_NUMBER = rf"(?:\d{{1,3}}|[ivxlcdm]+|(?:{_WORDS})(?:[- ](?:{_WORDS}))?)"
NUMBERED = re.compile(rf"^(chapter|part|book|section|volume|act|letter|stave|canto|अध्याय)\s+(?:the\s+)?({_NUMBER}|[\u0966-\u096f]+)"
                      rf"(?:\s*[:.\-–—]+\s*(.*)|\s+(.+)|)$", re.I)
NAMED = re.compile(r"^(prologue|epilogue|preface|foreword|introduction|afterword|acknowledge?ments|dedication|"
                   r"appendix(?:\s+\w{1,3})?|interlude|conclusion|author['’]s note|about the author|"
                   r"(?:table of )?contents)\s*[:.]?$", re.I)
CONTENTS = re.compile(r"^(?:table of )?contents\s*[:.]?$", re.I)
FRONT = re.compile(r"copyright|©|all rights reserved|isbn", re.I)
_SMALL = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in", "into", "nor", "of", "on", "or", "the",
          "to", "with", "is", "de", "la", "le"}


def strip_leader(line: str) -> str:
    """Remove the dots and page number a contents page puts after a title."""
    return re.sub(r"\s*(?:\.{2,}|(?:\s\.){2,}|…|\t|\s{3,})\s*[\divxlc]*\s*$", "", line, flags=re.I).strip()


def looks_like_title(text: str) -> bool:
    words = re.findall(r"[^\W\d_][\w'’]*", text)
    if not words or len(text) > 80 or re.search(r"[.,;:]$", text):
        return False
    return text.isupper() or all(word[0].isupper() or word.lower() in _SMALL for word in words)


def is_bare_number(line: str) -> bool:
    match = NUMBERED.match(line.strip())
    return bool(match) and not (match.group(3) or match.group(4))


def is_heading_line(line: str) -> bool:
    line = strip_leader(line.strip())
    if not line or len(line) > 100:
        return False
    if NAMED.match(line):
        return True
    match = NUMBERED.match(line)
    if not match:
        return False
    if match.group(4):  # "Chapter 1 The Beginning" yes, "Part two of the plan failed." no
        return looks_like_title(match.group(4))
    return True


def title_key(title: str) -> str:
    return re.sub(r"[\W_]+", "", strip_leader(title).lower())
