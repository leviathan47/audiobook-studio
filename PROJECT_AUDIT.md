# Project audit

State of the repository on 2026-12-29 at commit `4f480cf`, before this work, and what was done about each finding.

## What was there

A FastAPI backend in one 700-line file, a React interface in one 1,500-line file, an extractor for PDF, EPUB and TXT, a thin wrapper around edge-tts, and an older Streamlit prototype. The 5 existing tests passed, and the interface built with one lint warning.

## Findings

| # | Finding | Effect | Now |
| --- | --- | --- | --- |
| 1 | The browser called a fixed address on another port, allowed only from port 5173 | "Failed to fetch" when Vite chose another port or the backend was on a different one | Fixed: one address for everything, and a proxy in development |
| 2 | Error replies that weren't JSON crashed the interface's error handling | Meaningless messages | Fixed |
| 3 | A restart lost the job. The user was told to upload the book again | Lost work | Fixed: jobs are stored and resume. Tested by killing the app during a narration |
| 4 | No retries. One network failure lost a whole chapter | Unreliable on long books | Fixed: four attempts for each paragraph, and finished paragraphs are kept |
| 5 | Books were limited to 50,000 characters, about one hour | No full-length books | Fixed: tested importing 512,000 characters |
| 6 | One failed chapter blocked the merged file for good, with no way to retry | Dead end | Fixed |
| 7 | DOCX import was described but did not exist | Missing feature | Added, with HTML |
| 8 | PDF headers, page numbers and line breaks were read aloud | Poor narration | Fixed |
| 9 | Text files not in UTF-8 lost characters silently | Damaged text | Fixed, with a warning |
| 10 | The library showed made-up books with made-up progress, one of them (1984) still under copyright in the US | Misleading | Removed |
| 11 | Any website open in the browser could send requests to the backend | Security | Fixed: requests from other sites and other computers are refused |
| 12 | Word and EPUB files were unpacked without a size limit | A small file could fill the memory | Fixed |
| 13 | Chapters were joined without checking volume | Uneven sound | Fixed: every chapter is brought to one level and checked |
| 14 | Settings, Discover and "Continue listening" pages did nothing real | Unfinished | Replaced by working pages |
| 15 | Versions were unpinned, and Streamlit was installed for a prototype no longer used | Slow, fragile setup | Minimum versions set. Streamlit moved to `requirements-legacy.txt` |

The FFmpeg fallback path for Free Download Manager was kept. Sonora needs only `ffmpeg`, not `ffprobe`, because that copy may not include it.

## Licences to settle

These matter if Sonora itself, or audio made with it, is sold. This is a list of things to check, not legal advice.

- **PyMuPDF** (PDF reading) is AGPL or a paid licence, and **EbookLib** (EPUB reading) is AGPL. Selling Sonora as closed software, or offering it as a website, would mean buying a licence or replacing them. pypdfium2 has a permissive licence and could replace PyMuPDF.
- **Kokoro**, the offline voice model, is Apache 2.0, which allows commercial use. The package that runs it uses GPL parts (phonemizer and eSpeak NG). It is optional and installed separately.
- **Piper** is GPL. It is also optional and installed separately.
- **edge-tts** uses the voice service inside Microsoft's Edge browser, which is not a documented public service. It can change without notice. Check Microsoft's terms before selling recordings made with it. Azure Speech is the paid, licensed way to get similar voices and would fit in as another engine.
- **The animation** uses Z-Image-Turbo, Qwen3-4B-Instruct-2507, Depth Anything V2 Small and CLIPSeg, all Apache 2.0, and the programs stable-diffusion.cpp and llama.cpp, both MIT. All allow commercial use. They are downloaded only when the person asks. Paintings can still look like something protected: don't describe characters from modern films or books you have no right to.
- **FFmpeg** comes with the imageio-ffmpeg package. That build contains x264 and is GPL, which matters if Sonora is ever sold as closed software.
- The bundled fonts, Literata, Hanken Grotesk and Playfair Display, are under the Open Font License, and the Phosphor icons are MIT. Both allow this use.
- The 26 paintings used as covers are from The Metropolitan Museum of Art's Open Access collection, which it places in the public domain (CC0). Each one's artist, year and page is in `sonora/assets/paintings/paintings.json`.
