# Sonora

Sonora turns a book you have the right to use into a finished audiobook, on your own computer.

Drop in a PDF, EPUB, Word, text or HTML file. Sonora finds the chapters and cleans up the text. You check it, choose voices and press Narrate. You get audiobook files with chapters and a cover, and a kit for YouTube with a video, thumbnail, subtitles and description.

## Start it

On Windows, nothing has to be installed first:

1. [Download Sonora](https://github.com/leviathan47/audiobook-studio/archive/refs/heads/main.zip), right-click the file and choose **Extract All**.
2. Open the new folder and double-click **`start.bat`**. If Windows shows a blue warning, choose **More info**, then **Run anyway**.

The first start downloads about 200 MB and takes a few minutes. After that, Sonora opens in your browser by itself. Keep its window open while you use it.

On macOS or Linux, install Python 3.10 or newer and run `./start.sh`. The Settings page shows whether everything Sonora needs was found.

## What it does

- **Import**: finds chapters from the book's own contents list, headings or wording. Removes page headers, page numbers and footnote numbers, and lists everything it removed.
- **Edit**: change text, rename, reorder, split, join or leave out chapters. The imported text can always be restored.
- **Voices**: hundreds of free Microsoft Edge voices, with speed and pitch. Characters and single chapters can have their own voice. Fix names that are read wrongly.
- **Narrate**: runs in the background, retries failures and continues after a restart. After an edit, only the changed paragraphs are recorded again.
- **Sound**: even volume, adjustable pauses, optional music and ambience, and a check of every chapter.
- **Listen**: the words light up as they are read. Speed, chapter list, sleep timer, and your place is remembered.
- **Covers**: the book's own cover when it has one. If not, one of 26 famous paintings, or your own picture.
- **Export**: M4B, MP3, AAC or WAV, whole or by chapter, with a cover and a file list. Choose how large the files may be.
- **Animation**: Sonora picks a scene from the book, paints it and makes it move behind the YouTube video. Change the description and paint it again as often as you like.
- **Publish**: video, thumbnail, subtitles, title, description, tags and chapter times. Sonora never uploads anything.

## The book's own animation

On the Finish step, choose YouTube and press the button. It works in Windows, on your own computer, and is free. The first time, it downloads 6.7 GB of painting tools. A graphics card with 4 GB is meant to be enough, but the speed on such a card hasn't been measured yet.

## Voices that work without internet

Edge voices send the text to Microsoft. Kokoro voices run on your computer, in English, Hindi, Spanish, French, Italian and Portuguese. Close Sonora, double-click **`add-local-voices.bat`** (about 350 MB to download), and start Sonora again. On macOS or Linux:

```sh
venv/bin/python -m pip install -r requirements-local-voices.txt
venv/bin/python -m sonora.tts.kokoro
```

[Piper](https://github.com/OHF-Voice/piper1-gpl) voices also work: install `piper-tts` in the same way and put the voice files in `data/voices/piper`. Each Piper voice has its own licence, so read its model card before selling anything made with it.

## Free to use

Every feature is free. There are no paid voices, credits or subscriptions. To show a "Support Sonora" link, put the address of your donation page in `frontend/.env.local` and build the interface again (see below). Donating never unlocks anything.

```
VITE_DONATE_URL=https://your-donation-page
```

## Your books

Everything is in one folder: books, audio and settings. In Windows that is `%LOCALAPPDATA%\Sonora\data`, so a newer download of Sonora finds the same books. On other systems, or if there already is a `data` folder next to `start.bat`, it is that `data` folder. Copy it to make a backup. Audiobooks made with the first version of Sonora (the `output` folder) are copied into the library automatically.

Only use books you wrote, books in the public domain, or books you have permission to record. Before selling, read "Licences to settle" in [PROJECT_AUDIT.md](PROJECT_AUDIT.md).

## Known limits

- Edge voices with "multilingual" in their name are much slower than the others. On 2026-12-29 they read about 3 times faster than speech, and ordinary ones about 20 times.
- Scanned PDFs are read on your computer. Expect a few wrong letters, so look through the text before narrating.
- Sonora is for one person on one computer. It has no accounts and refuses connections from other computers.

## For developers

```sh
pip install -r requirements-dev.txt
python -m pytest -q                     # needs FFmpeg, not the internet
uvicorn backend.main:app --reload       # API on port 8000
cd frontend && npm ci && npm run dev   # interface, passes /api to port 8000
npm run lint && npm run build           # commit frontend/dist too: it is what people run
```

See [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP.md](ROADMAP.md) and [TASKS.md](TASKS.md). `SONORA_DATA_DIR` moves the data folder, `SONORA_PAINTING_DIR` the painting tools, and `SONORA_FFMPEG` points to a particular FFmpeg.
