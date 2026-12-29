"""Kokoro voices, which run entirely on this computer.

The model is under the Apache 2.0 licence. To install the voices, run add-local-voices.bat, or:
    pip install -r requirements-local-voices.txt
    python -m sonora.tts.kokoro
"""

import hashlib
import sys
import threading
import urllib.request
from importlib.util import find_spec
from pathlib import Path

from ..manuscript.narration import sentences
from .base import Capabilities, Speech, TTSError, TTSProvider, Voice
from .languages import language_name
from .local import join_sentences

SOURCE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL, STYLES = "kokoro-v1.0.onnx", "voices-v1.0.bin"
FILES = {
    MODEL: "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    STYLES: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}

# First letter of a voice name -> (locale, language code). Kokoro's Japanese and Chinese voices are left out
# because this package turns those languages into sounds poorly.
_LANGUAGES = {"a": ("en-US", "en-us"), "b": ("en-GB", "en-gb"), "h": ("hi-IN", "hi"), "e": ("es-ES", "es"),
              "f": ("fr-FR", "fr-fr"), "i": ("it-IT", "it"), "p": ("pt-BR", "pt-br")}
_NAMES = ("af_heart af_alloy af_aoede af_bella af_jessica af_kore af_nicole af_nova af_river af_sarah af_sky am_adam "
          "am_echo am_eric am_fenrir am_liam am_michael am_onyx am_puck am_santa bf_alice bf_emma bf_isabella bf_lily "
          "bm_daniel bm_fable bm_george bm_lewis ef_dora em_alex em_santa ff_siwis hf_alpha hf_beta hm_omega hm_psi "
          "if_sara im_nicola pf_dora pm_alex pm_santa").split()


class KokoroProvider(TTSProvider):
    id = "kokoro"
    label = "Kokoro voices, on this computer"
    description = "Natural voices in seven languages and accents. They work without internet, and your text stays here."
    capabilities = Capabilities(rate=True, pitch=False, offline=True, sentence_times=True)
    concurrency = 1

    def __init__(self, folder: Path):
        self._folder = folder
        self._lock = threading.Lock()
        self._model = None

    def status(self) -> tuple[bool, str]:
        if find_spec("kokoro_onnx") and all((self._folder / name).is_file() for name in FILES):
            return True, ""
        return False, "Not installed. To add them, close Sonora, run add-local-voices.bat, and start Sonora again."

    def voices(self) -> list[Voice]:
        if not self.status()[0]:
            return []
        result = []
        for name in _NAMES:
            locale = _LANGUAGES[name[0]][0]
            result.append(Voice(f"kokoro:{name}", name[3:].capitalize(), locale, language_name(locale),
                                "Female" if name[1] == "f" else "Male", self.id))
        return result

    def speak(self, text: str, voice: str, rate: int = 0, pitch: int = 0) -> Speech:
        ready, reason = self.status()
        if not ready:
            raise TTSError(f"Kokoro voices aren't ready. {reason}", retry=False)
        if voice not in _NAMES:
            raise TTSError(f"There is no Kokoro voice called \"{voice}\".", retry=False)
        import numpy
        from kokoro_onnx import Kokoro
        pieces, frequency = [], 24_000
        with self._lock:
            try:
                if self._model is None:
                    self._model = Kokoro(str(self._folder / MODEL), str(self._folder / STYLES))
                for sentence in sentences(text):
                    if not any(ch.isalnum() for ch in sentence):
                        continue
                    audio, frequency = self._model.create(sentence, voice=voice, speed=1 + rate / 100,
                                                          lang=_LANGUAGES[voice[0]][1])
                    pcm = (numpy.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
                    pieces.append((pcm, sentence))
            except Exception as error:
                raise TTSError("The Kokoro voice couldn't read this passage.", retry=False) from error
        if not pieces:
            raise TTSError("The voice produced no audio for this text.", retry=False)
        return join_sentences(pieces, frequency)


def download(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        target = folder / name
        if target.is_file():
            print(f"{name} is already here.")
            continue
        partial = target.with_name(name + ".part")
        digest, done = hashlib.sha256(), 0
        with urllib.request.urlopen(SOURCE + name, timeout=60) as source, partial.open("wb") as output:
            total = int(source.headers.get("Content-Length") or 0)
            while chunk := source.read(1 << 20):
                output.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                print(f"\rDownloading {name}: {done // 1_000_000} of {total // 1_000_000} MB", end="", flush=True)
        print()
        if digest.hexdigest() != expected:
            partial.unlink()
            sys.exit(f"{name} arrived damaged. Run this again.")
        partial.replace(target)


if __name__ == "__main__":
    from ..config import load_config
    download(load_config().kokoro_dir)
    print("Kokoro voices are ready. Start Sonora and look on the Voices page.")
