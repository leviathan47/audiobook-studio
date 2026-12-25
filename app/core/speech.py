import asyncio
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import edge_tts


# Kokoro is an optional local engine. Install requirements-kokoro.txt and
# download its model assets before selecting a Kokoro voice.
KOKORO_VOICES = {
    "kokoro:af_heart": "a", "kokoro:af_bella": "a",
    "kokoro:af_nicole": "a", "kokoro:af_sarah": "a",
    "kokoro:af_sky": "a", "kokoro:af_alloy": "a",
    "kokoro:af_aoede": "a", "kokoro:af_kore": "a",
    "kokoro:af_nova": "a", "kokoro:af_river": "a",
    "kokoro:am_adam": "a", "kokoro:am_echo": "a",
    "kokoro:am_eric": "a", "kokoro:am_fenrir": "a",
    "kokoro:am_liam": "a", "kokoro:am_michael": "a",
    "kokoro:am_onyx": "a", "kokoro:am_puck": "a",
    "kokoro:bf_alice": "b", "kokoro:bf_emma": "b",
    "kokoro:bf_isabella": "b", "kokoro:bf_lily": "b",
    "kokoro:bm_daniel": "b", "kokoro:bm_fable": "b",
    "kokoro:bm_george": "b", "kokoro:bm_lewis": "b",
    "kokoro:hf_alpha": "h", "kokoro:hf_beta": "h",
    "kokoro:hm_omega": "h", "kokoro:hm_psi": "h",
    "kokoro:jf_alpha": "j", "kokoro:jf_gongitsune": "j",
    "kokoro:jf_nezumi": "j", "kokoro:jf_tebukuro": "j",
    "kokoro:jm_kumo": "j",
    "kokoro:ef_dora": "e", "kokoro:em_alex": "e",
    "kokoro:ff_siwis": "f", "kokoro:if_sara": "i",
    "kokoro:im_nicola": "i", "kokoro:pf_dora": "p",
    "kokoro:pm_alex": "p",
}


@lru_cache(maxsize=8)
def _kokoro_pipeline(language_code):
    try:
        from kokoro import KPipeline
    except ImportError as error:
        raise RuntimeError(
            "Kokoro is not installed. Follow the optional setup in "
            "docs/voices-and-engines.md."
        ) from error
    return KPipeline(lang_code=language_code)


def available_voice_ids():
    """Voice IDs accepted by the API (Edge plus optional Kokoro presets)."""
    return {
        "en-US-AriaNeural", "en-US-GuyNeural",
        "en-US-JennyNeural", "en-GB-RyanNeural",
        *KOKORO_VOICES.keys(),
    }


async def _generate_kokoro(text, output_path, voice):
    import numpy as np
    import soundfile as sf

    language_code = KOKORO_VOICES[voice]
    speaker = voice.split(":", 1)[1]
    pipeline = _kokoro_pipeline(language_code)

    def synthesize():
        chunks = []
        for _graphemes, _phonemes, audio in pipeline(text, voice=speaker):
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            chunks.append(np.asarray(audio, dtype=np.float32).reshape(-1))
        if not chunks:
            raise RuntimeError("Kokoro did not produce any audio.")
        return np.concatenate(chunks)

    audio = await asyncio.to_thread(synthesize)
    wav_path = Path(output_path).with_suffix(".kokoro.wav")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required to convert Kokoro audio to MP3.")
    try:
        await asyncio.to_thread(sf.write, str(wav_path), audio, 24000)
        result = await asyncio.to_thread(
            subprocess.run,
            [ffmpeg, "-y", "-i", str(wav_path), "-codec:a", "libmp3lame",
             "-q:a", "3", str(output_path)],
            capture_output=True, text=True, timeout=600,
        )
        if result.returncode != 0:
            raise RuntimeError("Kokoro MP3 conversion failed: " + result.stderr[-1000:])
    finally:
        wav_path.unlink(missing_ok=True)


async def generate_audio(text, output_path, voice):
    """Generate an MP3 using Edge TTS or the optional local Kokoro engine."""
    if not text or not text.strip():
        raise ValueError("Cannot generate audio from empty text.")

    if voice in KOKORO_VOICES:
        await _generate_kokoro(text, output_path, voice)
        return

    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(str(output_path))


def create_audio(text, output_path, voice):
    """Synchronous helper for scripts; do not call inside an active event loop."""
    asyncio.run(generate_audio(text, output_path, voice))
