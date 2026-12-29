# Architecture

Sonora is one Python program that serves an API and a built React interface from the same address. It stores everything in one folder and needs no other services.

```
sonora/
  config.py  settings.py  storage.py  logs.py  errors.py  legacy.py
  ingest/       file -> ordered blocks (one reader for each format)
  manuscript/   blocks -> clean chapters -> narration plan
  tts/          speech engines behind one interface, cache, retries
  audio/        FFmpeg, chapter rendering, quality checks, book assembly
  jobs/         queue, narration job, export and publishing jobs
  painting/     the book's animation: downloads, choosing a scene, painting, movement
  publishing/   artwork, metadata, subtitles, video
  api/          FastAPI routes
frontend/src/   ui/ (shared), pages/, project/ (one file for each tab)
backend/main.py, app/core/   kept so older commands and imports still work
```

## From file to audiobook

1. **Read.** A reader returns `Block`s: headings, paragraphs and scene breaks. Anything it leaves out goes into `Document.removed` with a reason.
2. **Chapters.** `build_chapters` prefers the file's own contents list, then headings, then wording like "Chapter 3". Contents pages, copyright pages and Project Gutenberg notices are kept as unticked chapters. A book with no chapters is divided into parts.
3. **Plan.** `plan_chapter` turns text and settings into `Segment`s: words, voice, speed, pitch and the pause that follows. A segment is one paragraph, or part of one when a character speaks. The plan's hash is stored with the finished audio, so a chapter is out of date exactly when its plan has changed.
4. **Speech.** `SpeechEngine` looks in the cache, keyed by engine, voice, speed, pitch and text. Otherwise it calls the engine, with up to four attempts.
   Two to four chapters are worked on at once and share one pool of requests, so the voices never wait for mastering.
5. **Chapter.** Silence around each segment is cut and the planned pause added. One gain change sets the volume, and a limiter catches peaks. The result is a FLAC master, a listening MP3, sentence times and a waveform outline.
6. **Book.** `assemble` adds music, ambience and gaps, and lists every piece with its exact start. The pieces are WAV because joining FLAC files can lose audio. Audio files, chapter marks, subtitles and video all use that one list, so they agree.

## Rules worth keeping

- **Nothing is lost.** Files are written under a temporary name and then moved into place. A new export replaces the old one only when complete. Deleting a book hides it until it is deleted forever.
- **Jobs live in the database.** A job still marked as running at start-up was interrupted, so it is queued again. After three interruptions it is stopped. Narration and exports have separate lanes.
- **Engines differ.** Each one declares its `Capabilities`. To add one, subclass `TTSProvider` and list it in `SpeechEngine`.
- **Errors are for people.** `SonoraError` carries a message that can be shown as it is. Anything unexpected goes to `data/logs/sonora.log`.
- **Local only.** The server listens on 127.0.0.1, and checks the Host and Origin headers.
- **One process.** Do not run several Uvicorn workers on one data folder, because each would resume the other's jobs.

## Dependencies added

python-docx (Word files) and Pillow (covers). kokoro-onnx and piper-tts are optional. kokoro-onnx was chosen over the `kokoro` package because it doesn't need PyTorch and works with newer Python versions. framer-motion was removed. The interface uses Phosphor icons and fonts from Fontsource, all bundled, so nothing is loaded from the internet.
