"""Small, safe repairs to extracted text. Every change is counted for the import report."""

import re
import unicodedata
from collections import Counter

LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
# Joiners U+200C and U+200D stay: Hindi, Persian and other scripts need them.
_INVISIBLE = re.compile("[\u00ad\u200b\u2060\ufeff\u0000-\u0008\u000b\u000e-\u001f\u007f]")
_LIGATURE = re.compile("[" + "".join(LIGATURES) + "]")


def clean_text(text: str, counts: Counter | None = None) -> str:
    counts = counts if counts is not None else Counter()

    def apply(pattern, replacement, value, label):
        value, n = re.subn(pattern, replacement, value)
        if n:
            counts[label] += n
        return value

    text = apply(_INVISIBLE, "", text, "invisible characters removed")
    text = apply(_LIGATURE, lambda m: LIGATURES[m.group()], text, "joined letters separated")
    text = unicodedata.normalize("NFC", text)
    text = apply(r"(?<=[a-z])\s*¬\s*(?=[a-z])", "", text, "broken words rejoined")
    text = apply(r"(?<=\w) +(?=[,;:!?](?:\s|$))", "", text, "stray spaces before punctuation removed")
    text = apply(r"(?<![\w|])\|(?=\s+(?:am|was|have|had|will|would|could|can|do|did|think|know|said)\b)", "I", text,
                 "misread letters corrected")
    text = apply(r"([!?,;])\1{3,}", r"\1", text, "runs of repeated punctuation shortened")
    return re.sub(r"[ \t\u00a0]+", " ", text).strip()


def is_junk(text: str) -> bool:
    """A line with no letters or digits at all has nothing to narrate."""
    return not any(ch.isalnum() for ch in text)
