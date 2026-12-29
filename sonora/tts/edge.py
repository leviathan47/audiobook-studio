"""Microsoft Edge's online voices, through the edge-tts package. Needs an internet connection."""

import asyncio
import json
import logging
import time
from pathlib import Path

import aiohttp
import edge_tts
from edge_tts import exceptions as edge_errors

from .base import Capabilities, Mark, Speech, TTSError, TTSProvider, Voice
from .languages import language_name

log = logging.getLogger("sonora.tts.edge")

DEFAULT_VOICE = "edge:en-US-AriaNeural"
TICKS = 10_000_000  # offsets arrive in units of 100 nanoseconds

# Used until the full list has been downloaded once.
_STARTERS = [("en-US-AriaNeural", "Female"), ("en-US-GuyNeural", "Male"), ("en-US-JennyNeural", "Female"),
             ("en-GB-RyanNeural", "Male"), ("en-GB-SoniaNeural", "Female"), ("en-IN-NeerjaNeural", "Female"),
             ("en-IN-PrabhatNeural", "Male"), ("hi-IN-SwaraNeural", "Female"), ("hi-IN-MadhurNeural", "Male")]


class EdgeProvider(TTSProvider):
    id = "edge"
    label = "Microsoft Edge voices"
    description = "Hundreds of natural voices in many languages. Free, and needs an internet connection."
    capabilities = Capabilities(rate=True, pitch=True, offline=False, sentence_times=True)
    concurrency = 10

    def __init__(self, cache_dir: Path):
        self._list_file = cache_dir / "edge-voices.json"
        self._voices: list[Voice] | None = None
        self._retry_after = 0.0

    def _make(self, name: str, gender: str) -> Voice:
        locale = "-".join(name.split("-")[:-1])
        person = name.split("-")[-1].removesuffix("Neural").replace("Multilingual", " (multilingual)")
        return Voice(f"edge:{name}", person, locale, language_name(locale), gender, self.id)

    def at_once(self, voice: str) -> int:
        # Measured 2026-12-29: ordinary voices read 11 times faster than speech with 4 requests at once and 20 times
        # with 10. Multilingual ones read about 3 times faster with either, and with 10 a quarter of the requests failed.
        return 4 if "Multilingual" in voice else self.concurrency

    def voices(self) -> list[Voice]:
        if self._voices:
            return self._voices
        data = None
        fresh = self._list_file.is_file() and time.time() - self._list_file.stat().st_mtime < 7 * 86400
        if not fresh and time.monotonic() >= self._retry_after:
            try:
                raw = asyncio.run(asyncio.wait_for(edge_tts.list_voices(), 12))
                data = [[v["ShortName"], v.get("Gender", "")] for v in raw]
                self._list_file.write_text(json.dumps(data), encoding="utf-8")
            except Exception as error:
                self._retry_after = time.monotonic() + 60
                log.warning("voice list unavailable", extra={"error": repr(error)})
        if data is None and self._list_file.is_file():
            try:
                data = json.loads(self._list_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
        if data is None:
            return [self._make(name, gender) for name, gender in _STARTERS]
        self._voices = sorted((self._make(name, gender) for name, gender in data),
                              key=lambda v: (v.language, v.locale, v.name))
        return self._voices

    async def _stream(self, text, voice, rate, pitch) -> Speech:
        audio, marks = bytearray(), []
        request = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz",
                                       boundary="SentenceBoundary", receive_timeout=45)
        async for chunk in request.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
            elif chunk["type"] == "SentenceBoundary":
                start = chunk["offset"] / TICKS
                marks.append(Mark(start, start + chunk["duration"] / TICKS, chunk["text"]))
        return Speech(bytes(audio), "mp3", marks)

    def speak(self, text: str, voice: str, rate: int = 0, pitch: int = 0) -> Speech:
        try:
            speech = asyncio.run(asyncio.wait_for(self._stream(text, voice, rate, pitch), 180))
        except edge_errors.NoAudioReceived as error:
            raise TTSError("The voice service returned no audio. The voice may not support this language.") from error
        except aiohttp.ClientConnectorCertificateError as error:  # also a ValueError, so it must come first
            raise TTSError("The secure connection to the Microsoft voice service was refused. Antivirus or company "
                           "network software can cause this.", retry=False, offline=True) from error
        except aiohttp.ClientConnectorError as error:
            raise TTSError("Sonora can't reach the Microsoft voice service. Check your internet connection.",
                           offline=True) from error
        except aiohttp.ClientResponseError as error:
            busy = error.status == 429 or error.status >= 500
            raise TTSError("The voice service is busy." if busy else
                           f"The voice service refused the request (code {error.status}). "
                           "Updating the edge-tts package usually fixes this.", offline=not busy) from error
        except (edge_errors.EdgeTTSException, aiohttp.ClientError, asyncio.TimeoutError, OSError) as error:
            raise TTSError("The connection to the voice service was interrupted.") from error
        except ValueError as error:
            raise TTSError(f"The voice \"{voice}\" isn't valid.", retry=False) from error
        if not speech.audio:
            raise TTSError("The voice service returned no audio.")
        return speech
