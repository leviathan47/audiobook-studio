# Sonora voices and speech engines

Sonora remains free to use. There are no paid voice tiers or locked premium features. Donations are optional and do not unlock anything.

## Speech engines

### Edge TTS (default)
The four existing Edge voices continue to work without downloading a local model. They require an internet connection.

### Kokoro (optional local engine)
Kokoro is an open-weight 82M-parameter TTS model released under Apache 2.0. It runs locally and offers additional English, Hindi, Japanese, Spanish, French, Italian and Brazilian Portuguese presets. Model inference is heavier than Edge TTS and first use may download model assets.

Install the optional dependencies from the repository root:

```powershell
pip install -r requirements-kokoro.txt
```

Kokoro may also require a system installation of eSpeak NG, depending on your operating system. See the upstream setup instructions before installing it: https://github.com/hexgrad/kokoro

Kokoro voices are displayed in the narrator picker with a `Kokoro ·` label. Selecting one when the optional package is not installed produces a setup error; Edge voices remain available. FFmpeg must be installed and available on PATH for MP3 conversion and audiobook merging.

The app currently exposes a curated preset list, not every voice or language variant in every Kokoro release. Voice cloning is not included.

## Donations

The Support Sonora link is optional and appears only when `VITE_DONATE_URL` is configured in `frontend/.env.local`:

```dotenv
VITE_DONATE_URL=https://your-donation-page
```

Use a donation page you control (for example, a Ko-fi, Buy Me a Coffee, or GitHub Sponsors page). Sonora does not process or require donations, and donating does not change feature access.

## Free-first product direction

The intended product policy is:
- All current and future core features are free.
- No paid voice locks, subscriptions, usage credits, or feature paywalls.
- Donations are voluntary and provide no extra privileges.
- Keep local generation available so users can run Sonora without a paid TTS API.
- Clearly disclose model requirements, third-party licenses, and hardware needs.

## Planned advanced features (not yet implemented)

- Multiple speakers / character assignment and dialogue.
- Pronunciation dictionary and per-word overrides.
- Speaking-rate, pitch and pause controls where the selected engine supports them.
- More languages and voice previews.
- OCR for scanned PDFs.
- Better EPUB/PDF chapter editing and manual chapter splitting.
- Batch generation and durable background jobs.
- Export presets, chapter metadata and subtitles.

These are roadmap items, not features claimed to be available today.
