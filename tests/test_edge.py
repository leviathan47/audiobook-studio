"""The Edge engine against a stand-in for the edge-tts package, because tests must not need the internet."""

import aiohttp
import edge_tts
import pytest

from sonora.tts.base import TTSError
from sonora.tts.edge import EdgeProvider


@pytest.fixture
def edge(tmp_path):
    return EdgeProvider(tmp_path)


def fake(monkeypatch, chunks=(), error=None):
    seen = {}

    class Communicate:
        def __init__(self, text, voice, **options):
            seen.update(text=text, voice=voice, **options)

        async def stream(self):
            for chunk in chunks:
                yield chunk
            if error:
                raise error

    monkeypatch.setattr(edge_tts, "Communicate", Communicate)
    return seen


def test_audio_and_sentence_times(edge, monkeypatch):
    seen = fake(monkeypatch, [{"type": "audio", "data": b"ab"},
                              {"type": "SentenceBoundary", "offset": 1_000_000, "duration": 20_000_000, "text": "Hi."},
                              {"type": "audio", "data": b"cd"}])
    speech = edge.speak("Hi.", "en-US-AriaNeural", rate=-10, pitch=5)
    assert speech.audio == b"abcd" and speech.format == "mp3"
    assert (speech.marks[0].start, speech.marks[0].end) == (0.1, 2.1)
    assert (seen["rate"], seen["pitch"]) == ("-10%", "+5Hz")


@pytest.mark.parametrize("error,offline,retry", [
    (edge_tts.exceptions.NoAudioReceived("x"), False, True),
    (aiohttp.ClientConnectorError(None, OSError("x")), True, True),
    (aiohttp.ClientConnectorCertificateError(None, ValueError("x")), True, False),
    (ValueError("bad voice"), False, False),
])
def test_errors_are_explained(edge, monkeypatch, error, offline, retry):
    fake(monkeypatch, error=error)
    with pytest.raises(TTSError) as caught:
        edge.speak("Hi.", "x")
    assert (caught.value.offline, caught.value.retry) == (offline, retry)


def test_voice_list_falls_back_then_is_remembered(edge, monkeypatch, tmp_path):
    async def broken():
        raise OSError("offline")

    monkeypatch.setattr(edge_tts, "list_voices", broken)
    assert "edge:hi-IN-SwaraNeural" in {v.id for v in edge.voices()}

    async def working():
        return [{"ShortName": "ta-IN-PallaviNeural", "Gender": "Female"}]

    monkeypatch.setattr(edge_tts, "list_voices", working)
    assert [v.language for v in EdgeProvider(tmp_path).voices()] == ["Tamil"]
    monkeypatch.setattr(edge_tts, "list_voices", broken)
    assert [v.name for v in EdgeProvider(tmp_path).voices()] == ["Pallavi"]
