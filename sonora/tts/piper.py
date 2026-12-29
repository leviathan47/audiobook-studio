"""Piper voices, which run entirely on this computer. Optional: `pip install piper-tts`."""

import json
import threading
from importlib.util import find_spec
from pathlib import Path

from ..manuscript.narration import sentences
from .base import Capabilities, Mark, Speech, TTSError, TTSProvider, Voice
from .languages import language_name
from .local import join_sentences


class PiperProvider(TTSProvider):
    id = "piper"
    label = "Piper voices, on this computer"
    description = "Smaller, faster voices in many languages. They work without internet, and your text stays here."
    capabilities = Capabilities(rate=True, pitch=False, offline=True, sentence_times=True)
    concurrency = 1

    def __init__(self, folder: Path):
        self._folder = folder
        self._lock = threading.Lock()
        self._name: str | None = None
        self._model = None

    @staticmethod
    def _module():
        # The package was renamed from piper to piper_tts.
        return next((name for name in ("piper_tts", "piper") if find_spec(name)), None)

    def _models(self) -> dict[str, Path]:
        return {path.stem: path for path in sorted(self._folder.glob("*.onnx"))
                if path.with_suffix(".onnx.json").is_file()}

    def status(self) -> tuple[bool, str]:
        if self._module() is None:
            return False, "Not installed. The README explains how to add voices that work without internet."
        if not self._models():
            return False, f"Installed, but there are no voices yet. Put voice files in {self._folder}."
        return True, ""

    def voices(self) -> list[Voice]:
        if self._module() is None:
            return []
        result = []
        for name, path in self._models().items():
            try:
                config = json.loads(path.with_suffix(".onnx.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            locale = (config.get("language") or {}).get("code") or (config.get("espeak") or {}).get("voice") or ""
            result.append(Voice(f"piper:{name}", name, locale, language_name(locale), "", self.id))
        return result

    def speak(self, text: str, voice: str, rate: int = 0, pitch: int = 0) -> Speech:
        package = self._module()
        path = self._models().get(voice)
        if package is None or path is None:
            raise TTSError(f"The voice \"{voice}\" isn't on this computer. Choose another voice.", retry=False)
        module = __import__(package)
        with self._lock:
            if self._name != voice:
                try:
                    self._model = module.PiperVoice.load(path)
                except Exception as error:
                    raise TTSError(f"The voice file \"{voice}\" couldn't be opened. It may be damaged.",
                                   retry=False) from error
                self._name = voice
            scale = self._model.config.length_scale / (1 + rate / 100)
            chunks = list(self._model.synthesize(text, module.SynthesisConfig(length_scale=scale)))
        if not chunks:
            raise TTSError("The voice produced no audio for this text.", retry=False)

        texts = sentences(text)
        if len(texts) == len(chunks):
            return join_sentences([(c.audio_int16_bytes, t) for c, t in zip(chunks, texts)], chunks[0].sample_rate)
        # Piper cut the sentences differently, so time the whole passage as one.
        speech = join_sentences([(c.audio_int16_bytes, "") for c in chunks], chunks[0].sample_rate)
        speech.marks = [Mark(0.0, speech.marks[-1].end, text)]
        return speech
