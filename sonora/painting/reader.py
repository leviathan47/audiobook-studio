"""Reads the book and chooses scenes that its readers would recognise."""

import json
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from ..config import Config
from ..errors import Cancelled, SonoraError
from . import tools

SPACE = 11_000  # letters of the book that are shown to the reader

_FIGURE = {"type": "object", "additionalProperties": False, "required": ["who", "looks", "place", "doing"], "properties": {
    "who": {"type": "string", "maxLength": 60}, "looks": {"type": "string", "maxLength": 170},
    "place": {"type": "string", "enum": ["on the left", "in the middle", "on the right", "in the background"]},
    "doing": {"type": "string", "maxLength": 110}}}
_SCENE = {"type": "object", "additionalProperties": False,
          "required": ["chapter", "title", "setting", "figures", "objects", "light"], "properties": {
              "chapter": {"type": "integer"}, "title": {"type": "string", "maxLength": 60},
              "setting": {"type": "string", "maxLength": 260},
              "figures": {"type": "array", "minItems": 0, "maxItems": 4, "items": _FIGURE},
              "objects": {"type": "string", "maxLength": 200}, "light": {"type": "string", "maxLength": 120}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["scenes"], "properties": {
    "scenes": {"type": "array", "minItems": 3, "maxItems": 3, "items": _SCENE}}}


def passages(chapters: list[dict]) -> str:
    """The beginning and the middle of every chapter, as much of each as fits."""
    told = [c for c in chapters if c["included"] and len(c["text"]) > 200]
    if len(told) > 40:  # a very long book: chapters spread evenly over it
        told = [told[round(i * (len(told) - 1) / 39)] for i in range(40)]
    sample = "".join(c["text"][:400] for c in told[:5])
    foreign = sum(ord(ch) > 0x2FF for ch in sample) > len(sample) * 0.3  # these letters take more of the reader's memory
    each = max(160, (SPACE // 3 if foreign else SPACE) // max(1, len(told)) // 2)
    parts = []
    for number, chapter in enumerate(chapters, start=1):
        if chapter in told:
            text = " ".join(chapter["text"].split())
            middle = max(each, len(text) // 2)
            parts.append(f"[{number}] {chapter['title']}\n{text[:each]} ... {text[middle:middle + each]}")
    return "\n\n".join(parts)


def _question(title: str, author: str, text: str) -> str:
    return f"""These are passages from every chapter of the book "{title}"{f' by {author}' if author else ''}. The number of the chapter is in brackets.

{text}

Choose the 3 scenes that readers of this book remember best, the most famous one first, each from a different chapter. They become wide paintings behind the audiobook. Use only people, animals, places and things from this book.

For each scene:
- "setting": the place and what is around, as a painter would see it.
- "figures": the main character of the book first, then at most 3 others who are in this scene. "who" gives the name and what they are, such as "Tom, a boy of twelve" or "the Lion, a real lion". "looks" gives only the hair, fur, clothes and colours that the passages above really mention. Leave "looks" empty when they mention none, and never invent it: the painter knows the book. An animal stays an animal.
- "objects": the things that belong to this scene.
- "light": the time of day and where the light comes from. Lamps, candles, a fire or the moon are good.
Say only what can be seen. No feelings, sounds or written words."""


def choose(config: Config, title: str, author: str, chapters: list[dict], cancel: threading.Event, progress) -> list[dict]:
    """Three scenes, each with its chapter, title and a description for the painter."""
    program, port = tools.reader(config), _free_port()
    command = [str(program), "--model", str(tools.model(config, "reader.gguf")), "--host", "127.0.0.1", "--port", str(port),
               "--ctx-size", "8192", "--jinja", "--parallel", "1"]
    log = bytearray()
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               cwd=program.parent, creationflags=tools._FLAGS)
    threading.Thread(target=lambda: [log.extend(line) for line in process.stdout], daemon=True).start()
    try:
        _wait_until_ready(process, port, cancel, log)
        progress(0.15)
        answer = _ask(process, port, _question(title, author, passages(chapters)), cancel, log, progress)
    finally:
        process.kill()
        process.wait()
    book = f"{title} by {author}" if author else title
    return [scene for scene in (_scene(raw, chapters, book) for raw in answer["scenes"]) if scene]


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy: it is this computer


def _stopped(process, log) -> SonoraError:
    return SonoraError(tools.explain("The reading program", process.returncode, log.decode("utf-8", errors="replace")), status=500)


def _wait_until_ready(process, port, cancel, log) -> None:
    for _ in range(600):
        if cancel.wait(0.5):
            raise Cancelled
        if process.poll() is not None:
            raise _stopped(process, log)
        try:
            with _direct.open(f"http://127.0.0.1:{port}/health", timeout=5) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, OSError):
            continue
    raise SonoraError("The reading program took too long to start. Close other programs and try again.", status=500)


def _ask(process, port, question, cancel, log, progress) -> dict:
    body = {"messages": [{"role": "system", "content": "You are the art director of an audiobook. You know literature well. You answer in JSON, in English."},
                         {"role": "user", "content": question}],
            "temperature": 0.5, "seed": 4, "max_tokens": 2200, "stream": False,
            "response_format": {"type": "json_schema", "json_schema": {"name": "scenes", "schema": SCHEMA}}}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    result: dict = {}

    def work():
        try:
            with _direct.open(request, timeout=3600) as response:
                result["text"] = json.load(response)["choices"][0]["message"]["content"]
        except Exception as error:  # reported below, on the job's own thread
            result["error"] = error

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    began = time.monotonic()
    while thread.is_alive():
        if cancel.wait(0.5):
            raise Cancelled
        progress(0.15 + 0.85 * (1 - 1 / (1 + (time.monotonic() - began) / 90)))
    if "error" in result:
        if process.poll() is not None:
            raise _stopped(process, log)
        raise SonoraError("The reading program couldn't answer. Try again.", status=500) from result["error"]
    try:
        return json.loads(result["text"])
    except ValueError as error:
        raise SonoraError("The reading program's answer was cut off. Try again.", status=500) from error


def _sentence(text: str) -> str:
    text = " ".join(text.split()).strip(" ,;")
    return text[:1].upper() + text[1:].rstrip(".") + "." if text else ""


def _seen(text: str) -> str:
    """Without the reader's remarks about what the book doesn't say, which a painter can't use."""
    parts = [part.strip(" .") for part in text.split(",")]
    return ", ".join(part for part in parts if part and not re.search(r"\b(mention|specif|describ|unknown|not stated|none)", part, re.I))


def _scene(raw: dict, chapters: list[dict], book: str = "") -> dict | None:
    if not raw["setting"].strip():
        return None
    figures = [f for f in raw["figures"] if f["who"].strip()]
    lines = [f"An illustration of {book}." if book else "", _sentence(raw["setting"])]
    for figure in figures:
        who = re.sub(r"\s+", " ", figure["who"]).strip(" .")
        lines.append(_sentence(", ".join(part for part in (figure["place"], who, _seen(figure["looks"]), figure["doing"].strip(" .")) if part)))
    lines += [_sentence(raw["objects"]), _sentence(raw["light"])]
    number = raw["chapter"]
    chapter = chapters[number - 1]["title"] if 0 < number <= len(chapters) else ""
    return {"title": raw["title"].strip(" ."), "chapter": chapter, "figures": len(figures),
            "description": " ".join(line for line in lines if line)}
