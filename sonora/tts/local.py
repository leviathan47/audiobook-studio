"""Shared by the engines that run on this computer."""

import io
import wave

from .base import Mark, Speech


def join_sentences(pieces: list[tuple[bytes, str]], rate: int, gap: float = 0.25) -> Speech:
    """Join 16-bit mono sentences with a short gap, noting when each is spoken."""
    output, marks, position = io.BytesIO(), [], 0
    silence = b"\0\0" * int(rate * gap)
    with wave.open(output, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(rate)
        for index, (pcm, text) in enumerate(pieces):
            if index:
                target.writeframes(silence)
                position += len(silence) // 2
            target.writeframes(pcm)
            end = position + len(pcm) // 2
            marks.append(Mark(position / rate, end / rate, text))
            position = end
    return Speech(output.getvalue(), "wav", marks)
