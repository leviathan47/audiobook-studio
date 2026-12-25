from app.core.speech import KOKORO_VOICES, available_voice_ids


def test_existing_edge_voices_remain_available():
    voices = available_voice_ids()
    assert {
        "en-US-AriaNeural",
        "en-US-GuyNeural",
        "en-US-JennyNeural",
        "en-GB-RyanNeural",
    }.issubset(voices)


def test_kokoro_presets_are_registered_with_language_codes():
    assert KOKORO_VOICES["kokoro:af_heart"] == "a"
    assert KOKORO_VOICES["kokoro:bf_emma"] == "b"
    assert KOKORO_VOICES["kokoro:hf_alpha"] == "h"
    assert KOKORO_VOICES["kokoro:jf_alpha"] == "j"


def test_voice_registry_contains_multiple_languages():
    assert {"a", "b", "e", "f", "h", "i", "j", "p"}.issubset(
        set(KOKORO_VOICES.values())
    )


def test_unregistered_voice_is_not_advertised():
    assert "kokoro:unknown_voice" not in available_voice_ids()
