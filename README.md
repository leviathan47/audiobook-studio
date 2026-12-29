# Sonora

Sonora turns a book you have the right to use into a finished audiobook, on your own computer.

Drop in a PDF, EPUB, Word, text or HTML file. Sonora finds the chapters and cleans up the text. You check it, choose voices and press Narrate. You get audiobook files with chapters and a cover, and a kit for YouTube with a video, thumbnail, subtitles and description.

## Start it

You need three free programs, installed once:

| Program | Windows |
| --- | --- |
| [Python](https://www.python.org/downloads/) 3.10 or newer | Tick "Add python.exe to PATH" in the installer |
| [Node.js](https://nodejs.org/) 22 or newer | Use the normal installer |
| FFmpeg | Open a terminal and run `winget install Gyan.FFmpeg` |

Then double-click **`start.bat`** (on macOS or Linux, run `./start.sh`). The first start takes a few minutes. After that, Sonora opens in your browser by itself. Keep its window open while you use it.

The Settings page shows whether everything Sonora needs was found.

## What it does

- **Import**: finds chapters from the book's own contents list, headings or wording. Removes page headers, page numbers and footnote numbers, and lists everything it removed.
- **Edit**: change text, rename, reorder, split, join or leave out chapters. The imported text can always be restored.
- **Voices**: hundreds of free Microsoft Edge voices, with speed and pitch. Characters and single chapters can have their own voice. Fix names that are read wrongly.
- **Narrate**: runs in the background, retries failures and continues after a restart. After an edit, only the changed paragraphs are recorded again.
- **Sound**: even volume, adjustable pauses, optional music and ambience, and a check of every chapter.
- **Listen**: the words light up as they are read. Speed, chapter list, sleep timer, and your place is remembered.
- **Covers**: the book's own cover when it has one. If not, one of 26 famous paintings, or your own picture.
- **Export**: M4B, MP3, AAC or WAV, whole or by chapter, with a cover and a file list.
- **Publish**: video, thumbnail, subtitles, title, description, tags and chapter times. Sonora never uploads anything.

## Voices that work without internet

Edge voices send the text to Microsoft. Kokoro voices run on your computer, in English, Hindi, Spanish, French, Italian and Portuguese. Close Sonora, double-click **`add-local-voices.bat`** (about 350 MB to download), and start Sonora again. On macOS or Linux:

```sh
venv/bin/python -m pip install -r requirements-local-voices.txt
venv/bin/python -m sonora.tts.kokoro
```

[Piper](https://github.com/OHF-Voice/piper1-gpl) voices also work: install `piper-tts` in the same way and put the voice files in `data/voices/piper`. Each Piper voice has its own licence, so read its model card before selling anything made with it.

## Free to use

Every feature is free. There are no paid voices, credits or subscriptions. To show a "Support Sonora" link, put the address of your donation page in `frontend/.env.local` and start Sonora again. Donating never unlocks anything.

```
VITE_DONATE_URL=https://your-donation-page
```

## Your books

Everything is in the `data` folder: books, audio and settings. Copy that folder to make a backup. Audiobooks made with the first version of Sonora (the `output` folder) are copied into the library automatically.

Only use books you wrote, books in the public domain, or books you have permission to record. Before selling, read "Licences to settle" in [PROJECT_AUDIT.md](PROJECT_AUDIT.md).

## Known limits

- Scanned PDFs are read on your computer. Expect a few wrong letters, so look through the text before narrating.
- Sonora is for one person on one computer. It has no accounts and refuses connections from other computers.

## For developers

```sh
pip install -r requirements-dev.txt
python -m pytest -q                     # needs FFmpeg, not the internet
uvicorn backend.main:app --reload       # API on port 8000
cd frontend && npm install && npm run dev   # interface, passes /api to port 8000
npm run lint && npm run build
```

See [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP.md](ROADMAP.md) and [TASKS.md](TASKS.md). `SONORA_DATA_DIR` moves the data folder, and `SONORA_FFMPEG` points to a particular FFmpeg.
