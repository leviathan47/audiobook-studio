"""The narration job: render every chapter that is missing, changed or asked for."""

import logging

from ..audio.render import render_chapter
from ..errors import Cancelled, SonoraError
from ..manuscript.narration import plan_chapter, plan_hash
from ..storage import Storage
from ..tts.base import TTSError
from ..tts.engine import SpeechEngine
from .manager import JobContext

log = logging.getLogger("sonora.jobs.narrate")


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
        total, before, failures, offline = sum(sizes.values()), 0, 0, 0
        folder = storage.config.project_dir(project["id"]) / "audio"

        for number, chapter in enumerate(chapters, start=1):
            segments, digest = plans[chapter["id"]]
            size = sizes[chapter["id"]]
            context.progress(before / total, f"Narrating \"{chapter['title']}\" ({number} of {len(chapters)})")
            try:
                # Mastering takes the last tenth of each chapter.
                render = render_chapter(engine, segments, folder, f"{chapter['id']}-{digest}",
                                        project["settings"].audio.loudness, context.cancel,
                                        lambda done: context.progress((before + done * 0.9) / total))
            except Cancelled:
                raise
            except (TTSError, SonoraError) as error:
                failures += 1
                storage.update_chapter(chapter["id"], error=error.message)
                log.warning("chapter failed", extra={"chapter": chapter["id"], "error": error.message})
                offline = offline + 1 if getattr(error, "offline", False) else 0
                if offline:
                    raise SonoraError(f"{error.message} Finished chapters are saved. Press Retry to continue.") from error
                if getattr(error, "status", 0) in (503, 507):
                    raise
            else:
                old = chapter["render"]
                storage.update_chapter(chapter["id"], render={**render, "plan": digest}, error=None)
                if old and old["file"] != render["file"]:
                    for name in (old["file"], old["listen"]):
                        (folder / name).unlink(missing_ok=True)
            before += size
        if failures:
            raise SonoraError(f"{failures} of {len(chapters)} chapters couldn't be narrated. The rest are saved. "
                              "The reason is shown on each chapter.")
        return f"Narrated {len(chapters)} chapter{'s' if len(chapters) != 1 else ''}"
    return narrate
