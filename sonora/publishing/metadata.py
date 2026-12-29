"""Titles, descriptions, tags and chapter timestamps for a video site, within YouTube's limits."""

TITLE_LIMIT, DESCRIPTION_LIMIT, TAGS_LIMIT = 100, 5000, 500


def clock(seconds: float) -> str:
    total = int(seconds)
    hours, minutes, rest = total // 3600, total // 60 % 60, total % 60
    return f"{hours}:{minutes:02d}:{rest:02d}" if hours else f"{minutes}:{rest:02d}"


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def build(project: dict, starts: list[tuple[str, float]], duration: float) -> dict:
    settings = project["settings"]
    book, own = settings.book, settings.publish
    author = project["author"]
    by = f" by {author}" if author else ""
    notes: list[str] = []

    title = own.title.strip() or f"{project['title']}{by} | Full audiobook"
    if len(title) > TITLE_LIMIT:
        notes.append(f"The title is over {TITLE_LIMIT} characters, so it was shortened.")
    title = _shorten(title, TITLE_LIMIT).replace("<", "").replace(">", "")

    timestamps = "\n".join(f"{clock(start)} {name}" for name, start in starts)
    ends = [start for _, start in starts[1:]] + [duration]
    if len(starts) < 3:
        notes.append("YouTube shows chapters only when there are at least three.")
    elif any(end - start < 10 for (_, start), end in zip(starts, ends)):
        notes.append("YouTube ignores all chapter times when any chapter is shorter than 10 seconds.")

    intro = own.description.strip() or book.description.strip() or f"The complete audiobook of {project['title']}{by}."
    credits = [f"Written by {author}" if author else "", f"Narrated by {book.narrator}" if book.narrator else "",
               "Narrated with a computer-generated voice" if own.mention_ai else "", book.copyright,
               "The book is in the public domain." if settings.rights == "public_domain" else ""]
    ending = "\n".join(line for line in credits if line)
    room = DESCRIPTION_LIMIT - len(ending) - len(intro) - 30
    if room < 0:
        intro = _shorten(intro, max(200, len(intro) + room))
        notes.append("The description was shortened to fit.")
        room = DESCRIPTION_LIMIT - len(ending) - len(intro) - 30
    listed = timestamps
    if len(listed) > room:
        listed = ""
        notes.append("The chapter times don't fit in the description. Put chapters.txt in the first comment instead.")
    description = "\n\n".join(part for part in (intro, f"Chapters\n{listed}" if listed else "", ending) if part)
    description = description.replace("<", "").replace(">", "")

    wanted = [t.strip() for t in own.tags.split(",") if t.strip()] or [
        t for t in (project["title"], author, f"{project['title']} audiobook", "audiobook", "full audiobook",
                    book.genre if book.genre != "Audiobook" else "", "audiobook with subtitles") if t]
    tags, size = [], 0
    for tag in dict.fromkeys(tag.replace("<", "").replace(">", "") for tag in wanted):
        cost = len(tag) + 1 + (2 if " " in tag else 0)
        if size + cost > TAGS_LIMIT:
            notes.append("Some tags were left out to stay under 500 characters.")
            break
        tags.append(tag)
        size += cost
    if own.mention_ai:
        notes.append("When you upload, answer YouTube's question about altered or synthetic content.")
    return {"title": title, "description": description, "tags": ", ".join(tags), "timestamps": timestamps,
            "language": project["language"], "duration": round(duration, 3), "notes": notes}
