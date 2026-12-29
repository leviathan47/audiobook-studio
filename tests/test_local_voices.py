import io
import sys
import types
import wave

import pytest

from sonora.tts import kokoro
from sonora.tts.base import TTSError
from sonora.tts.kokoro import KokoroProvider
from sonora.tts.piper import PiperProvider


def test_engines_without_files_say_what_to_do(tmp_path):
    for provider in (KokoroProvider(tmp_path), PiperProvider(tmp_path)):
        ready, reason = provider.status()
        assert not ready and reason
        assert provider.voices() == []
    with pytest.raises(TTSError, match="add-local-voices") as caught:
        KokoroProvider(tmp_path).speak("Hello.", "af_heart")
    assert caught.value.retry is False


def test_kokoro_times_each_sentence(tmp_path, monkeypatch):
    numpy = pytest.importorskip("numpy")
    seen = []

    class Model:
        def __init__(self, *paths):
            pass

        def create(self, text, voice, speed, lang):
            seen.append((text, voice, speed, lang))
            return numpy.full(12_000, 0.5, dtype="float32"), 24_000

    monkeypatch.setitem(sys.modules, "kokoro_onnx", types.SimpleNamespace(Kokoro=Model))
    monkeypatch.setattr(kokoro, "find_spec", lambda name: True)
    for name in kokoro.FILES:
        (tmp_path / name).write_bytes(b"x")
    provider = KokoroProvider(tmp_path)
    assert {v.language for v in provider.voices()} == {"English", "Hindi", "Spanish", "French", "Italian", "Portuguese"}
    speech = provider.speak("वह गया। फिर लौटा।", "hf_alpha", rate=20)
    assert [(s[0], s[1], s[3]) for s in seen] == [("वह गया।", "hf_alpha", "hi"), ("फिर लौटा।", "hf_alpha", "hi")]
    assert seen[0][2] == pytest.approx(1.2)
    assert [(m.start, m.end) for m in speech.marks] == [(0, 0.5), (0.75, 1.25)]
    with wave.open(io.BytesIO(speech.audio)) as audio:
        assert audio.getnframes() == 30_000
