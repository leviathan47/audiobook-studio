"""Turning planned segments into one finished chapter."""

import array
import os
import sys
import wave
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from pathlib import Path

from ..errors import Cancelled, SonoraError
from ..manuscript.narration import Segment
from ..tts.base import TTSError
from ..tts.engine import CachedSpeech, SpeechEngine
from . import ffmpeg, quality

RATE = 44_100
PEAKS = 480
_WINDOW = RATE // 100
_QUIET = 110  # about -50 dB
_DECODERS = max(2, min(6, (os.cpu_count() or 2) - 1))


def decode(path: Path, cancel=None, gain: float = 0) -> bytes:
    return ffmpeg.run(["-i", path, "-af", f"volume={gain:.2f}dB", "-ac", "1", "-ar", RATE, "-f", "s16le", "pipe:1"], binary=True, cancel=cancel)


def trim(pcm: bytes) -> tuple[bytes, float]:
    """Cut the silence an engine adds around its speech. Returns the audio and the seconds cut from the start."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()

    def loud(position):
        window = samples[position:position + _WINDOW]
        return max(window) > _QUIET or min(window) < -_QUIET

    starts = range(0, len(samples), _WINDOW)
    first = next((p for p in starts if loud(p)), None)
    if first is None:
        return b"", 0.0
    last = next(p for p in reversed(starts) if loud(p))
    begin = max(0, first - 4 * _WINDOW)
    end = min(len(samples), last + 9 * _WINDOW)
    return pcm[begin * 2:end * 2], begin / RATE


def balance(segments: list[Segment], speech: list[CachedSpeech], cancel=None) -> dict[str, float]:
    """How much to turn each voice down, in dB, so that all of them are as loud as the quietest."""
    voices = {segment.voice for segment in segments}
    if len(voices) < 2:
        return dict.fromkeys(voices, 0.0)
    levels = {}
    for voice in voices:
        # The longest passages give the steadiest measurement.
        longest = sorted((i for i, s in enumerate(segments) if s.voice == voice), key=lambda i: -len(segments[i].text))
        measured = [quality.loudness(speech[i].path, cancel) for i in longest[:5]]
        measured = [level for level in measured if level is not None and level > -60]
        if measured:
            levels[voice] = sum(measured) / len(measured)
    quietest = min(levels.values(), default=0)
    return {voice: max(-12.0, quietest - levels.get(voice, quietest)) for voice in voices}


def _synthesise(engine: SpeechEngine, segments: list[Segment], cancel, progress, pool) -> list[CachedSpeech]:
    """Fetch every segment, a few at a time. Results come back in reading order."""
    results: list[CachedSpeech] = []
    futures = [pool.submit(engine.speak, s.text, s.voice, s.rate, s.pitch, cancel) for s in segments]
    done = 0
    try:
        for segment, future in zip(segments, futures):
            try:
                results.append(future.result())
            except TTSError as error:
                excerpt = segment.text[:60] + ("…" if len(segment.text) > 60 else "")
                raise TTSError(f"{error.message} It stopped at: \"{excerpt}\"", offline=error.offline) from error
            done += len(segment.text)
            progress(done)
    finally:
        for future in futures:
            future.cancel()
    return results


def _decoded(segments: list[Segment], speech: list[CachedSpeech], gains: dict[str, float], cancel):
    """The audio of every segment in reading order. Several are decoded ahead: starting a program is slow in Windows."""
    with ThreadPoolExecutor(_DECODERS, thread_name_prefix="decode") as pool:
        ahead = deque()
        waiting = iter(zip(segments, speech))
        try:
            while True:
                for segment, item in islice(waiting, _DECODERS * 2 - len(ahead)):
                    ahead.append((segment, item, pool.submit(lambda s, i: trim(decode(i.path, cancel, gains[s.voice])), segment, item)))
                if not ahead:
                    return
                segment, item, future = ahead.popleft()
                yield segment, item, future.result()
        finally:
            for _, _, future in ahead:
                future.cancel()


def _write_peaks(path: Path, cancel) -> list[int]:
    """A small outline of the waveform, 0 to 100, for drawing."""
    rate = 2000
    raw = ffmpeg.run(["-i", path, "-ac", "1", "-ar", rate, "-f", "s16le", "pipe:1"], binary=True, cancel=cancel)
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    count = min(PEAKS, max(1, len(samples) // 20))
    size = len(samples) / count
    peaks = []
    for index in range(count):
        window = samples[int(index * size):max(int(index * size) + 1, int((index + 1) * size))]
        peaks.append(max(max(window), -min(window)) if window else 0)
    top = max(peaks) or 1
    return [round(peak / top * 100) for peak in peaks]


def master(source: Path, target: Path, loudness: str, cancel=None) -> None:
    """One gain change to reach the target level, and a limiter that only touches stray peaks."""
    goal = quality.TARGETS[loudness]
    level = quality.loudness(source, cancel)
    if level is None or level <= -69:
        raise SonoraError("The audio is silent.")
    gain = max(-30.0, min(30.0, goal["lufs"] - level))
    ceiling = 10 ** (goal["peak"] / 20)
    ffmpeg.run(["-i", source, "-map", "0:a:0", "-af",
                f"aformat=channel_layouts=mono,volume={gain:.2f}dB,aresample=176400,"
                f"alimiter=limit={ceiling:.4f}:level=false:attack=5:release=60:latency=true,aresample={RATE}",
                "-ar", RATE, "-ac", "1", "-sample_fmt", "s16", "-c:a", "flac", target], cancel=cancel)


def render_chapter(engine: SpeechEngine, segments: list[Segment], folder: Path, name: str, loudness: str,
                   cancel, progress, pool: ThreadPoolExecutor) -> dict:
    """Create `name`.flac (the master) and `name`.mp3 (for listening). `progress` receives characters done.
    `pool` fetches the speech, and may be shared by several chapters."""
    if not segments:
        raise SonoraError("This chapter has no words to narrate. Add text, or leave the chapter out.")
    speech = _synthesise(engine, segments, cancel, progress, pool)
    gains = balance(segments, speech, cancel)
    folder.mkdir(parents=True, exist_ok=True)
    raw = folder / f"{name}.raw.wav"
    flac, mp3 = folder / f"{name}.flac", folder / f"{name}.mp3"
    working = [raw, folder / f"{name}.part.flac", folder / f"{name}.part.mp3"]
    marks, clock, spoken = [], 0, 0
    try:
        with wave.open(str(raw), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(RATE)
            lead = int(RATE * 0.5)
            output.writeframes(b"\0\0" * lead)
            clock += lead
            for index, (segment, item, (pcm, cut)) in enumerate(_decoded(segments, speech, gains, cancel)):
                if cancel.is_set():
                    raise Cancelled
                length = len(pcm) // 2
                if not length:
                    raise SonoraError(f"The voice stayed silent for: \"{segment.text[:60]}\"")
                start = clock / RATE
                for number, mark in enumerate(item.marks):
                    begin = max(0.0, mark.start - cut)
                    # Edge's sentences overlap by a moment, so each ends no later than the next begins.
                    later = item.marks[number + 1].start - cut if number + 1 < len(item.marks) else length / RATE
                    end = min(length / RATE, later, mark.end - cut)
                    if begin < end:
                        marks.append([round(start + begin, 3), round(start + end, 3), mark.text])
                if not item.marks:
                    marks.append([round(start, 3), round(start + length / RATE, 3), segment.text])
                output.writeframes(pcm)
                last = index == len(segments) - 1
                pause = b"\0\0" * int(RATE * (1.0 if last else segment.pause))
                output.writeframes(pause)
                clock += length + len(pause) // 2
                spoken += length
        master(raw, working[1], loudness, cancel)
        with ThreadPoolExecutor(2, thread_name_prefix="finish") as finish:
            listening = finish.submit(ffmpeg.run, ["-i", working[1], "-c:a", "libmp3lame", "-compression_level", "7", "-b:a", "96k",
                                                   working[2]], cancel=cancel)
            measured = finish.submit(quality.measure, working[1], cancel)
            peaks = _write_peaks(working[1], cancel)
            levels = measured.result()
            listening.result()
        working[1].replace(flac)
        working[2].replace(mp3)
    finally:
        for path in working:
            path.unlink(missing_ok=True)
    characters = sum(len(s.text) for s in segments)
    return {"file": flac.name, "listen": mp3.name, "duration": round(clock / RATE, 3), "marks": marks,
            "peaks": peaks, "levels": levels, "checks": quality.checks(levels, loudness, characters, spoken / RATE)}
