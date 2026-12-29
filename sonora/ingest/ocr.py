"""Reading scanned pages with Tesseract, which PyMuPDF contains. Everything happens on this computer.

Only a small language file (Apache 2.0) is downloaded, once for each language. Pages are read by separate
processes, because the engine can't share one, and each finished page is saved so an interrupted job can continue.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from ..config import ROOT
from ..errors import Cancelled, SonoraError

SOURCE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/"
_TABLE = """
eng en English 7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2
hin hi Hindi 4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825
ara ar Arabic e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729
ben bn Bengali 31163084c279aaebd376216f0c3d5c17ad4b5fee8db49dae79c20000b5de5964
nld nl Dutch ced0e5e046a84c908a6aa7accbef9a232c4a5d9a8276691b81c6ee64d02963f6
fra fr French ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca
deu de German 19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d
guj gu Gujarati fa69658614b4946a9afae8853d67e0689838803dfa3d12c2e35ec53ee6f8df34
ind id Indonesian 69786901da87ab8766c1ea7fbb10b28f2110c14da3f6c8f2735df131fba95d88
ita it Italian b8f89e1e785118dac4d51ae042c029a64edb5c3ee42ef73027a6d412748d8827
kan kn Kannada bd31e6b6ae93271e3bcf5383d306d8eefbb91542937cd6d735a5930c970e61d8
mal ml Malayalam bd05cbf1b197e7810d2903419aedb06f9ef77bfedf50b358673c1d18d707cdb4
mar mr Marathi 0ba3f2d116972e72fe9e176bc84c38e81dfb6670f4ed1f7f6c8e16a27da7cb61
nep ne Nepali 280ba9450b4f21afbf5985e0de87857b75a972577c50ef0603c141ddde4f1cb8
por pt Portuguese c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb
pan pa Punjabi 1ec0907fc3534065ea9ae190c6bb7ec9e5c74fd9d2fa996aaec7407f11ad8131
rus ru Russian e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225
spa es Spanish 6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464
tam ta Tamil d02fbec24be4b07e32e80d0ccfc3b6b67a3c5d61c9d0a7c8532677990912c6ec
tel te Telugu d10691fddd5b67802e1c12800ebb321d3b8bcd8d24a2ac3ff206f93188c04ab5
tur tr Turkish 7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7
urd ur Urdu 62e8250ce2a994106e313a82e26a516a39e2cf159d0ce3c5b5008387fd0d555f
"""
LANGUAGES = {code: {"id": code, "locale": locale, "name": name, "sha256": digest}
             for code, locale, name, digest in (line.split() for line in _TABLE.split("\n") if line)}
DPI = 300
LONGEST_SIDE = 4000  # pixels, so a page made from a phone photo doesn't fill the memory


def fetch_language(folder: Path, code: str) -> None:
    target = folder / f"{code}.traineddata"
    if target.is_file():
        return
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(f"{SOURCE}{code}.traineddata", timeout=60) as source:
            data = source.read(40_000_000)
    except OSError as error:
        raise SonoraError(f"Sonora couldn't download the {LANGUAGES[code]['name']} reading file. "
                          "Check your internet connection and press Retry. It's only needed once.") from error
    if hashlib.sha256(data).hexdigest() != LANGUAGES[code]["sha256"]:
        raise SonoraError("The reading file arrived damaged. Press Retry to download it again.")
    partial = target.with_suffix(".part")
    partial.write_bytes(data)
    partial.replace(target)


def read_pages(pdf: Path, numbers: list[int], language: str, tessdata: Path, work: Path, cancel, progress) -> dict:
    """Return {page number: lines}. `progress` receives the number of pages finished."""
    work.mkdir(parents=True, exist_ok=True)
    left = [n for n in numbers if not (work / f"{n}.json").is_file()]
    count = min(len(left), max(1, min(4, (os.cpu_count() or 2) - 1)))
    workers = []
    with tempfile.TemporaryFile() as log:
        try:
            for index in range(count):
                process = subprocess.Popen(
                    [sys.executable, "-m", "sonora.ingest.ocr", str(pdf), language, str(tessdata), str(work)],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log, cwd=ROOT,
                    env={**os.environ, "OMP_THREAD_LIMIT": "1"},
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                workers.append(process)
                process.stdin.write(json.dumps(left[index::count]).encode())
                process.stdin.close()
            while any(process.poll() is None for process in workers):
                if cancel.wait(0.4):
                    raise Cancelled
                progress(sum((work / f"{n}.json").is_file() for n in numbers))
        finally:
            for process in workers:
                if process.poll() is None:
                    process.kill()
                process.wait()
        if any(process.returncode for process in workers):
            log.seek(0)
            raise SonoraError("Reading the pages stopped unexpectedly. Finished pages are saved, so press Retry.") \
                from RuntimeError(log.read()[-2000:].decode(errors="replace"))
    return {n: json.loads((work / f"{n}.json").read_text(encoding="utf-8")) for n in numbers}


def tidy(text: str, language: str) -> str:
    words = text.split()
    if len(words) >= 8 and max(map(len, words)) <= 3 and len(set("".join(words).lower())) <= 6:
        return "* * *"  # a row of stars or dots, misread as letters
    if language == "eng":  # a lone l or | is a misread I
        text = re.sub(r"(^|[\s'‘“\"(])[l|](?=[\s'’])", r"\1I", text)
    return text


def _worker(pdf: str, language: str, tessdata: str, work: str) -> None:
    import pymupdf

    from .pdf import page_lines
    with pymupdf.open(pdf) as source:
        for number in json.load(sys.stdin):
            page = source[number - 1]
            dpi = max(36, min(DPI, int(LONGEST_SIDE * 72 / max(page.rect.width, page.rect.height))))
            read = page.get_textpage_ocr(flags=0, language=language, dpi=dpi, full=True, tessdata=tessdata)
            lines = page_lines(page, read)
            for line in lines:
                line["text"] = tidy(line["text"], language)
            target = Path(work) / f"{number}.json"
            partial = target.with_suffix(".part")
            partial.write_text(json.dumps(lines, ensure_ascii=False), encoding="utf-8")
            partial.replace(target)


if __name__ == "__main__":
    _worker(*sys.argv[1:])
