# Sonora — Audiobook Studio

Sonora is a free audiobook studio. It has a React/Vite frontend and a FastAPI backend that extracts text from PDF, EPUB and TXT files, generates chapter MP3s, and can merge or ZIP the results. Edge TTS is available by default; an optional local Kokoro engine adds more voices and languages.

> **Development status:** This repository is an MVP, not a production-ready public SaaS. It currently stores jobs and audio on the local filesystem, uses in-process background tasks, and does not provide user authentication or private per-user storage. Do not deploy it with private user content on a public server yet.

## Free-first policy\n\nAll core features are intended to remain free. There are no paid voice tiers, subscriptions, credits, or feature paywalls. Optional donations may support development but never unlock features. See [voice engine and donation setup](docs/voices-and-engines.md).\n\n## Project structure

- `frontend/` — React 19 + Vite user interface.
- `backend/main.py` — FastAPI upload, generation, progress, library and download API.
- `app/core/extractor.py` — PDF, EPUB and TXT extraction and chapter detection.
- `app/core/speech.py` — Edge TTS and optional local Kokoro MP3 generation.
- `app/main.py` — older Streamlit interface retained for reference.
- `output/` — local generated files and job metadata (ignored by Git).

## Requirements

- Python 3.10 or newer.
- Node.js supported by the installed Vite version.
- FFmpeg for merging chapter MP3 files. Make sure `ffmpeg` is available on PATH. The backend also has a Windows-specific fallback path for one local installation.

## Run locally (Windows PowerShell)

From the repository root:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal (normally http://localhost:5173).

To point the frontend at another API host, copy `frontend/.env.example` to `frontend/.env.local`, set `VITE_API_URL`, and restart the Vite server. The default remains `http://127.0.0.1:8000`.

The API health endpoint is http://127.0.0.1:8000/api/health and interactive API documentation is at http://127.0.0.1:8000/docs.

## Automated checks

Run the Python extraction tests from the repository root:

```powershell
python -m pytest -q
```

Run the frontend checks from `frontend/`:

```powershell
npm run lint
npm run build
```

GitHub Actions runs these checks on pushes to `main` and `sonora/**` branches and on pull requests.

## Current MVP limits

- Upload formats: PDF, EPUB and TXT.
- Maximum upload size: 25 MB.
- Maximum extracted text: 50,000 characters per book.
- Edge TTS generation requires an internet connection.\n- Optional Kokoro generation runs locally; install it separately with `pip install -r requirements-kokoro.txt` and follow [the setup guide](docs/voices-and-engines.md).
- Chapter detection for TXT/PDF is heuristic; scanned PDFs need OCR, which is not included.
- EPUB chapter order follows the EPUB spine.
- Background generation is in-process and can be interrupted by a server restart.
- Job metadata and generated audio are stored locally in `output/`.

## Important production gaps

The current local-file MVP is intended for local/self-hosted use, not as a public multi-user service. Before operating a public hosted instance, add owner-scoped storage, authentication/authorization, upload scanning and stronger resource limits, rate limiting, observability, backups, retention/deletion controls, and durable background workers. Donations are optional and should be linked through `VITE_DONATE_URL`; Sonora does not handle payments itself.

## Git hygiene

Do not commit `.env` files, credentials, uploaded books, generated audio, or the local `output/` directory. Keep secrets in environment variables and use `.env.example` only for placeholder names.
