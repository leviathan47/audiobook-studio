"""Engine registry, audio cache and retries. The rest of Sonora only talks to this."""

import hashlib
import json
import logging
import random
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

from ..audio import ffmpeg
from ..config import Config
from ..errors import Cancelled, SonoraError
from .base import Mark, Speech, TTSError, TTSProvider, Voice
from .edge import EdgeProvider
from .kokoro import KokoroProvider
from .piper import PiperProvider

log = logging.getLogger("sonora.tts")
CACHE_VERSION = 1
MAX_ATTEMPTS = 7  # a long book meets every hiccup of an online service sooner or later


@dataclass
class CachedSpeech:
    path: Path
    marks: list[Mark]


class SpeechEngine:
    def __init__(self, config: Config, providers: list[TTSProvider] | None = None):
        self._cache = config.cache_dir / "speech"
        self._cache.mkdir(parents=True, exist_ok=True)
        providers = providers or [EdgeProvider(config.cache_dir), KokoroProvider(config.kokoro_dir),
                                  PiperProvider(config.piper_dir)]
        self.providers = {provider.id: provider for provider in providers}
        self.retry_delay = 1.5

    def describe(self) -> list[dict]:
        result = []
        for provider in self.providers.values():
            ready, reason = provider.status()
            result.append({"id": provider.id, "label": provider.label, "description": provider.description,
                           "ready": ready, "reason": reason, "capabilities": asdict(provider.capabilities)})
        return result

    def voices(self) -> list[Voice]:
        return [voice for provider in self.providers.values() for voice in provider.voices()]

    def resolve(self, voice_id: str) -> tuple[TTSProvider, str]:
        provider_id, _, name = voice_id.partition(":")
        provider = self.providers.get(provider_id)
        if provider is None or not name:
            raise SonoraError("The chosen voice isn't available. Pick another one.")
        return provider, name

    def concurrency(self, voice_ids: set[str]) -> int:
        return min((provider.at_once(name) for provider, name in map(self.resolve, voice_ids)), default=1)

    def _key(self, provider: TTSProvider, name: str, text: str, rate: int, pitch: int) -> str:
        # An engine that ignores pitch must not miss the cache because pitch changed.
        rate = rate if provider.capabilities.rate else 0
        pitch = pitch if provider.capabilities.pitch else 0
        content = json.dumps([CACHE_VERSION, provider.id, name, rate, pitch, text], ensure_ascii=False)
        return hashlib.sha256(content.encode()).hexdigest()

    def _find(self, key: str) -> CachedSpeech | None:
        info = self._cache / key[:2] / f"{key}.json"
        try:
            data = json.loads(info.read_text(encoding="utf-8"))
            path = info.with_name(data["file"])
            if path.stat().st_size > 0:
                return CachedSpeech(path, [Mark(*mark) for mark in data["marks"]])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def _store(self, key: str, speech: Speech) -> CachedSpeech:
        folder = self._cache / key[:2]
        folder.mkdir(exist_ok=True)
        audio, suffix = speech.audio, speech.format
        if suffix == "wav":
            audio, suffix = ffmpeg.run(["-i", "pipe:0", "-f", "flac", "pipe:1"], stdin=audio, binary=True), "flac"
        path = folder / f"{key}.{suffix}"
        info = {"file": path.name, "marks": [[m.start, m.end, m.text] for m in speech.marks]}
        unique = f".{threading.get_ident()}.tmp"
        for target, content in ((path, audio), (folder / f"{key}.json", json.dumps(info, ensure_ascii=False).encode())):
            temporary = target.with_name(target.name + unique)
            temporary.write_bytes(content)
            temporary.replace(target)
        return CachedSpeech(path, speech.marks)

    def speak(self, text: str, voice_id: str, rate: int = 0, pitch: int = 0,
              cancel: threading.Event | None = None) -> CachedSpeech:
        """Return cached speech, or create it with retries. Raises TTSError or Cancelled."""
        provider, name = self.resolve(voice_id)
        key = self._key(provider, name, text, rate, pitch)
        found = self._find(key)
        if found:
            return found
        cancel = cancel or threading.Event()
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if cancel.is_set():
                raise Cancelled
            try:
                return self._store(key, self._checked(provider.speak(text, name, rate, pitch), text))
            except TTSError as error:
                log.warning("speech attempt failed", extra={"attempt": attempt, "voice": voice_id,
                                                            "error": error.message, "cause": repr(error.__cause__)})
                if not error.retry or attempt == MAX_ATTEMPTS:
                    raise
            if cancel.wait(self.retry_delay * 2 ** min(attempt - 1, 4) * random.uniform(0.8, 1.2)):
                raise Cancelled
        raise AssertionError("unreachable")

    @staticmethod
    def _checked(speech: Speech, text: str) -> Speech:
        """Catch replies that were cut off part of the way through."""
        if speech.format == "mp3" and speech.marks and len(text) > 200:
            spoken = sum(len(mark.text) for mark in speech.marks)
            if spoken < len(text) * 0.6:
                raise TTSError("The voice service stopped before the end of the passage.")
        return speech
