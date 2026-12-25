import asyncio

import edge_tts


async def generate_audio(text, output_path, voice):
    """Generate one MP3 file from text using the selected Edge TTS voice."""
    if not text or not text.strip():
        raise ValueError("Cannot generate audio from empty text.")

    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(str(output_path))


def create_audio(text, output_path, voice):
    """Synchronous helper for scripts; do not call inside an active event loop."""
    asyncio.run(generate_audio(text, output_path, voice))
