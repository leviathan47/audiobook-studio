"""The narration job: render every chapter that is missing, changed or asked for."""

import logging
import os
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from itertools import islice

from ..audio.render import render_chapter
from ..errors import Cancelled, SonoraError
from ..manuscript.narration import plan_chapter, plan_hash
from ..storage import Storage
from ..tts.base import TTSError
from ..tts.engine import SpeechEngine
from .manager import JobContext

log = logging.getLogger("sonora.jobs.narrate")
CHAPTERS_AT_ONCE = max(2, min(4, (os.cpu_count() or 2) // 2))


def plan_for(project: dict, chapter: dict):
    settings = project["settings"]
    segments = plan_chapter(chapter["title"], chapter["text"], settings, chapter["settings"], chapter["kind"])
    return segments, plan_hash(segments, settings.audio.loudness)


def chapter_state(storage: Storage, project: dict, chapter: dict) -> str:
    """"none", "ready" or "outdated" (the text or settings changed after it was narrated)."""
    render = chapter["render"]
    if not render or not (storage.config.project_dir(project["id"]) / "audio" / render["file"]).is_file():
        return "none"
    if render.get("legacy"):
        return "ready" if chapter["text"] == chapter["original_text"] else "outdated"
    return "ready" if render["plan"] == plan_for(project, chapter)[1] else "outdated"


def make_narrate(storage: Storage, engine: SpeechEngine):
    def narrate(context: JobContext) -> str:
        project = storage.project(context.project_id)
        wanted = context.params.get("chapters")
        chapters = [c for c in storage.chapters(project["id"]) if c["included"]
                    and (wanted is None or c["id"] in wanted)]
        chapters = [c for c in chapters if chapter_state(storage, project, c) != "ready"]
        if not chapters:
            return "Every chapter was already up to date"
        plans = {c["id"]: plan_for(project, c) for c in chapters}
        sizes = {key: max(1, sum(len(s.text) for s in plan[0])) for key, plan in plans.items()}
        total, failures = sum(sizes.values()), 0
        folder = storage.config.project_dir(project["id"]) / "audio"
        spoken = dict.fromkeys(sizes, 0.0)  # letters done in each chapter
        stop = threading.Event()  # set when the job is cancelled, or when going on makes no sense

        def one(chapter: dict, speech: ThreadPoolExecutor) -> None:
            if stop.is_set():
                raise Cancelled
            key, (segments, digest) = chapter["id"], plans[chapter["id"]]

            def done(letters):
                spoken[key] = letters * 0.9  # mastering takes the rest

            render = render_chapter(engine, segments, folder, f"{key}-{digest}", project["settings"].audio.loudness, stop, done, speech)
            old = chapter["render"]
            storage.update_chapter(key, render={**render, "plan": digest}, error=None)
            if old and old["file"] != render["file"]:
                for name in (old["file"], old["listen"]):
                    (folder / name).unlink(missing_ok=True)

        said = None

        def report(running):
            nonlocal said
            number, chapter = next((pair for pair in running.values()), (len(chapters), chapters[-1]))
            message = f"Narrating \"{chapter['title']}\" ({number} of {len(chapters)})"
            context.progress(sum(spoken.values()) / total, message if message != said else None)
            said = message

        voices = {segment.voice for segments, _ in plans.values() for segment in segments}
        # Speech is asked for in reading order. While one chapter is mastered, the voices already read the next.
        with ThreadPoolExecutor(engine.concurrency(voices), thread_name_prefix="speech") as speech, \
                ThreadPoolExecutor(CHAPTERS_AT_ONCE, thread_name_prefix="chapter") as pool:
            running = {}
            waiting = iter(enumerate(chapters, start=1))
            try:
                while True:
                    for number, chapter in islice(waiting, CHAPTERS_AT_ONCE - len(running)):
                        running[pool.submit(one, chapter, speech)] = number, chapter
                    if not running:
                        break
                    report(running)
                    for future in wait(running, timeout=0.3, return_when=FIRST_COMPLETED).done:
                        _, chapter = running.pop(future)
                        try:
                            future.result()
                        except Cancelled:
                            raise
                        except (TTSError, SonoraError) as error:
                            failures += 1
                            storage.update_chapter(chapter["id"], error=error.message)
                            log.warning("chapter failed", extra={"chapter": chapter["id"], "error": error.message})
                            if getattr(error, "offline", False):
                                raise SonoraError(f"{error.message} Finished chapters are saved. Press Retry to continue.") from error
                            if getattr(error, "status", 0) in (503, 507):
                                raise
                        spoken[chapter["id"]] = sizes[chapter["id"]]
            finally:
                stop.set()
                speech.shutdown(wait=False, cancel_futures=True)
        if failures:
            raise SonoraError(f"{failures} of {len(chapters)} chapters couldn't be narrated. The rest are saved. "
                              "The reason is shown on each chapter.")
        return f"Narrated {len(chapters)} chapter{'s' if len(chapters) != 1 else ''}"
    return narrate
