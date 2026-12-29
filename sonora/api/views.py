"""What the interface receives: storage rows turned into plain JSON."""

from ..jobs.narrate import chapter_state
from ..manuscript.narration import sentences
from ..publishing import artwork
from ..storage import Storage

CHARACTERS_PER_SECOND = 15.0


def estimate(characters: int, rate: int) -> float:
    return round(characters / (CHARACTERS_PER_SECOND * (1 + rate / 100)), 1)


def chapter_summary(storage: Storage, project: dict, chapter: dict) -> dict:
    render = chapter["render"]
    state = chapter_state(storage, project, chapter)
    rate = chapter["settings"].rate
    rate = project["settings"].narration.rate if rate is None else rate
    return {
        "id": chapter["id"], "title": chapter["title"], "kind": chapter["kind"], "note": chapter["note"],
        "included": chapter["included"], "characters": len(chapter["text"]), "words": len(chapter["text"].split()),
        "settings": chapter["settings"].model_dump(), "state": state, "error": chapter["error"],
        "edited": chapter["text"] != chapter["original_text"] or chapter["title"] != chapter["original_title"],
        "estimate": estimate(len(chapter["text"]) + len(chapter["title"]), rate),
        "audio": None if state == "none" else {
            "url": f"/api/projects/{project['id']}/chapters/{chapter['id']}/audio?v={render['file']}",
            "duration": render["duration"], "peaks": render["peaks"], "checks": render["checks"],
        },
    }


def pictures(storage: Storage, project: dict) -> dict:
    look = artwork.look(project, storage.config.project_dir(project["id"]))
    cover = f"/api/projects/{project['id']}/cover?v={look['version']}"
    art = f"/api/paintings/{look['painting']}" if look["painting"] else f"{cover}&shape=book&size=1000"
    return {"look": look, "cover": f"{cover}&shape=book", "square": cover, "art": art}


def project_summary(storage: Storage, project: dict) -> dict:
    chapters = [c for c in storage.chapters(project["id"]) if c["included"]]
    states = [chapter_state(storage, project, c) for c in chapters]
    return {
        "id": project["id"], "title": project["title"], "author": project["author"],
        "created_at": project["created_at"], "updated_at": project["updated_at"],
        "scanned": project["report"].get("scanned", 0),
        "chapters": len(chapters), "ready": states.count("ready"),
        "duration": sum(c["render"]["duration"] for c, s in zip(chapters, states) if s != "none"),
        "estimate": estimate(sum(len(c["text"]) for c in chapters), project["settings"].narration.rate),
        "narrator": project["settings"].narration.voice,
        **pictures(storage, project),
    }


def opening(chapters: list[dict]) -> str:
    """The first words of the book, so a voice can be tried on them."""
    text = next((c["text"] for c in chapters if c["included"] and c["kind"] == "chapter" and c["text"].strip()), "")
    words = ""
    for sentence in sentences(" ".join(text[:1200].split())):
        if words and len(words) + len(sentence) > 240:
            break
        words = f"{words} {sentence}".strip()
        if len(words) > 120:
            break
    return words[:380]


def project_detail(storage: Storage, project: dict) -> dict:
    return {
        **project_summary(storage, project), "language": project["language"], "source_name": project["source_name"],
        "opening": opening(storage.chapters(project["id"])),
        "settings": project["settings"].model_dump(), "report": project["report"],
        "chapters": [chapter_summary(storage, project, c) for c in storage.chapters(project["id"])],
    }
