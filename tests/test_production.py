import io
import json
import re
import zipfile

import pytest
from conftest import BOOK, new_gate, wait_for_job
from PIL import Image

from sonora.audio import ffmpeg
from sonora.settings import ProjectSettings
from sonora.storage import Storage
from sonora.tts.base import TTSError


def narrate(client, project_id, **body):
    response = client.post(f"/api/projects/{project_id}/narrate", json=body)
    assert response.status_code == 202, response.text
    return wait_for_job(client, response.json()["id"])


def change_settings(client, project, **changes):
    settings = project["settings"]
    for key, value in changes.items():
        settings[key] = {**settings[key], **value} if isinstance(value, dict) else value
    response = client.patch(f"/api/projects/{project['id']}", json={"settings": settings})
    assert response.status_code == 200, response.text
    return response.json()


def decoded_seconds(path):
    """Counts real sound. A damaged file can claim a length it doesn't have."""
    return len(ffmpeg.run(["-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"],
                          binary=True)) / 2 / 8000


def probe(path):
    log = ffmpeg.run(["-i", path, "-f", "null", "-"]).split("Output #0")[0]
    hours, minutes, seconds = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log).groups()
    return log, int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def test_import_narrate_listen(client, import_text):
    project = import_text()
    assert project["opening"].startswith("The train came in late.") and set(project["look"]) >= {"painting", "ratio"}
    assert project["title"] == "The Winter Road"
    assert [c["title"] for c in project["chapters"]] == ["Chapter 1: Arrival", "Chapter 2: Departure"]
    job = narrate(client, project["id"])
    assert (job["status"], job["progress"]) == ("done", 1)

    project = client.get(f"/api/projects/{project['id']}").json()
    assert project["ready"] == 2
    for chapter in project["chapters"]:
        assert chapter["state"] == "ready"
        assert len(chapter["audio"]["peaks"]) > 50
        named = {check["name"]: check["ok"] for check in chapter["audio"]["checks"]}
        assert named["Volume"] and named["Peaks"], chapter["audio"]["checks"]
        part = client.get(chapter["audio"]["url"], headers={"Range": "bytes=0-99"})
        assert part.status_code == 206 and len(part.content) == 100
    marks = client.get(f"/api/projects/{project['id']}/chapters/{project['chapters'][0]['id']}/marks").json()
    assert marks[0][2] == "Chapter 1: Arrival"
    assert all(a[1] <= b[0] for a, b in zip(marks, marks[1:]))
    assert marks[-1][1] < project["chapters"][0]["audio"]["duration"]


def test_editing_one_paragraph_only_narrates_that_paragraph(client, import_text, provider):
    project = import_text()
    narrate(client, project["id"])
    first = project["chapters"][0]
    url = f"/api/projects/{project['id']}/chapters/{first['id']}"
    text = client.get(url).json()["text"]
    edited = client.patch(url, json={"text": text.replace("snow", "rain")}).json()
    assert (edited["state"], edited["edited"]) == ("outdated", True)
    provider.calls.clear()
    assert narrate(client, project["id"])["status"] == "done"
    assert provider.calls == [("By morning the rain had stopped.", "one")]
    assert client.post(f"{url}/original").json()["text"] == text


def test_failed_requests_are_retried(client, import_text, provider):
    project = import_text()
    provider.fail_times = {"snow": 2}
    assert narrate(client, project["id"])["status"] == "done"


def test_one_bad_chapter_does_not_lose_the_others(client, import_text, provider):
    project = import_text()
    provider.fail_times = {"snow": 99}
    job = narrate(client, project["id"])
    assert job["status"] == "failed" and "1 of 2" in job["error"]
    chapters = client.get(f"/api/projects/{project['id']}").json()["chapters"]
    assert [c["state"] for c in chapters] == ["none", "ready"]
    assert "By morning the snow" in chapters[0]["error"]
    provider.fail_times.clear()
    retried = client.post(f"/api/jobs/{job['id']}/retry").json()
    assert wait_for_job(client, retried["id"])["status"] == "done"


def test_losing_the_connection_stops_early(client, import_text, provider):
    project = import_text()
    provider.error = TTSError("No internet.", offline=True)
    provider.fail_times = {"": 999}
    job = narrate(client, project["id"])
    assert job["status"] == "failed" and "No internet." in job["error"] and "Retry" in job["error"]


def test_cancel_and_duplicate_jobs(client, import_text, provider):
    project = import_text()
    provider.gate = new_gate()
    url = f"/api/projects/{project['id']}/narrate"
    job = client.post(url, json={}).json()
    wait_for_job(client, job["id"], ("running",))
    assert client.post(url, json={}).status_code == 409
    assert client.delete(f"/api/projects/{project['id']}").status_code == 409
    client.post(f"/api/jobs/{job['id']}/cancel")
    provider.gate.set()
    assert wait_for_job(client, job["id"])["status"] == "cancelled"


def test_jobs_resume_after_a_restart(make_client, provider, config):
    provider.gate = new_gate()
    with make_client() as client:
        project = client.post("/api/projects", files={"file": ("a.txt", BOOK.encode())},
                              data={"voice": "fake:one"}).json()
        job = client.post(f"/api/projects/{project['id']}/narrate", json={}).json()
        wait_for_job(client, job["id"], ("running",))
        client.app.state.jobs._stopping.set()
        for event in client.app.state.jobs._cancels.values():
            event.set()
        provider.gate.set()
    assert Storage(config).job(job["id"])["status"] == "running"  # exactly what a crash leaves behind
    with make_client() as client:
        assert wait_for_job(client, job["id"])["status"] == "done"
        assert client.get(f"/api/projects/{project['id']}").json()["ready"] == 2


def test_a_job_that_keeps_crashing_the_app_is_given_up(client, import_text):
    storage = client.app.state.storage
    project = import_text()
    job = storage.create_job(project["id"], "test", {})
    storage.update_job(job["id"], status="running", attempts=3)
    storage.recover_jobs()
    assert storage.job(job["id"])["status"] == "failed"


def test_every_cover_is_readable(tmp_path):
    """The title's colour against what the painting looks like behind it."""
    from PIL import Image, ImageStat

    from sonora.publishing import artwork
    from sonora.settings import ProjectSettings

    def light(colour):
        parts = [c / 255 for c in colour]
        parts = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    for name in artwork.PAINTINGS:
        book = {"title": " ", "author": "", "settings": ProjectSettings(painting=name)}
        for image in (artwork.book_image(book, tmp_path, 600), artwork.cover_image(book, tmp_path, 400)):
            band = image.crop((0, 0, image.width, int(image.height * 0.3)))
            behind = light(ImageStat.Stat(band).mean)
            contrasts = [(max(behind, light(ink)) + 0.05) / (min(behind, light(ink)) + 0.05) for ink in (artwork._LIGHT, artwork._DARK)]
            assert max(contrasts) >= 5, name
        assert Image.open(artwork.painting_file(name)).width >= 1000, name


def test_a_book_keeps_its_own_cover(client, tmp_path):
    import pymupdf
    from PIL import Image

    Image.new("RGB", (600, 900), (190, 30, 40)).save(tmp_path / "front.png")
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=400, height=600)
        page.insert_image(page.rect, filename=str(tmp_path / "front.png"))
        page.insert_text((60, 90), "A Red Book")
        for number in range(1, 3):
            page = pdf.new_page(width=400, height=600)
            page.insert_text((60, 80), f"Chapter {number}", fontsize=22)
            page.insert_textbox((60, 110, 340, 500), "The rain had stopped before the train came in. " * 12, fontsize=11)
        data = pdf.tobytes()
    red = client.post("/api/projects", files={"file": ("red.pdf", data)}).json()
    assert red["settings"]["assets"]["cover"] and red["look"]["painting"] is None
    picture = Image.open(io.BytesIO(client.get(red["cover"]).content))
    assert abs(picture.width / picture.height - 2 / 3) < 0.02 and picture.getpixel((picture.width // 2, 200))[0] > 150
    plain = client.delete(f"/api/projects/{red['id']}/assets/cover").json()
    assert plain["look"]["painting"] and client.get(plain["art"]).status_code == 200


def test_export_with_music(client, import_text, tmp_path):
    project = import_text()
    pid = project["id"]
    assert client.post(f"/api/projects/{pid}/export", json={"formats": ["mp3"]}).status_code == 400
    project = change_settings(client, project, rights="own", book={"narrator": "Test Voice", "year": "2026"})
    assert client.post(f"/api/projects/{pid}/export", json={"formats": ["mp3"]}).status_code == 409
    narrate(client, pid)
    tune = ffmpeg.run(["-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-f", "mp3", "pipe:1"], binary=True)
    for slot in ("intro", "outro", "ambience"):
        assert client.put(f"/api/projects/{pid}/assets/{slot}", files={"file": ("t.mp3", tune)}).status_code == 200
    formats = ["m4b", "mp3", "chapters_mp3", "aac", "wav", "chapters_wav"]
    job = client.post(f"/api/projects/{pid}/export", json={"formats": formats}).json()
    done = wait_for_job(client, job["id"])
    assert done["status"] == "done", done["error"]

    root = client.app.state.storage.config.project_dir(pid) / "exports" / "audio"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert [c["title"] for c in manifest["chapters"]] == ["Intro", "Chapter 1: Arrival", "Chapter 2: Departure", "Outro"]
    assert manifest["chapters"][1]["start"] == pytest.approx(5.0, abs=0.05)
    for name in ("The Winter Road.m4b", "The Winter Road.mp3", "The Winter Road.wav", "The Winter Road.aac"):
        log, length = probe(root / name)
        if not name.endswith("aac"):
            assert length == pytest.approx(manifest["duration"], abs=0.12), name
        assert decoded_seconds(root / name) == pytest.approx(manifest["duration"], abs=0.12), name
        assert "44100 Hz" in log
        if name.endswith(("m4b", "mp3")):
            assert len(re.findall(r"Chapter #0:\d+", log)) == 4 and "Chapter 2: Departure" in log
            assert "attached pic" in log
    log, _ = probe(root / "Chapters (MP3)" / "002 Chapter 1 Arrival.mp3")
    assert re.search(r"track\s+: 2/4", log) and "192 kb/s" in log

    listing = client.get(f"/api/projects/{pid}/exports").json()["audio"]["files"]
    assert len(listing) == 4 + 4 + 4 + 2
    archive = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/exports/audio/zip").content))
    assert archive.testzip() is None and len(archive.namelist()) == len(listing)
    base = f"/api/projects/{pid}/exports/audio/file"
    assert client.get(f"{base}/The Winter Road.m4b").status_code == 200
    assert client.get(f"{base}/..%2F..%2Faudio").status_code == 404
    assert not list(root.parent.glob(".*"))


def test_publishing_kit(client, import_text):
    project = change_settings(client, import_text(), rights="public_domain")
    pid = project["id"]
    narrate(client, pid)
    job = client.post(f"/api/projects/{pid}/publish", json={}).json()
    done = wait_for_job(client, job["id"])
    assert done["status"] == "done", done["error"]
    root = client.app.state.storage.config.project_dir(pid) / "exports" / "publish"
    details = json.loads((root / "metadata.json").read_text(encoding="utf-8"))
    log, length = probe(root / "video.mp4")
    assert decoded_seconds(root / "video.mp4") == pytest.approx(details["duration"], abs=0.12)
    assert "1920x1080" in log and length == pytest.approx(details["duration"], abs=0.6)
    assert details["timestamps"].startswith("0:00 Chapter 1: Arrival\n0:")
    assert "computer-generated" in details["description"]
    assert any("at least three" in note for note in details["notes"])
    assert Image.open(root / "thumbnail.jpg").size == (1280, 720)
    assert Image.open(root / "cover.jpg").size == (3000, 3000)
    srt = (root / "subtitles.srt").read_text(encoding="utf-8")
    assert srt.startswith("1\n00:00:00,") and "By morning the snow had stopped." in srt


def test_chapter_editing(client, import_text):
    project = import_text()
    pid, (one, two) = project["id"], project["chapters"]
    base = f"/api/projects/{pid}/chapters"
    assert client.put(f"{base}/order", json={"ids": [one["id"]]}).status_code == 409
    order = client.put(f"{base}/order", json={"ids": [two["id"], one["id"]]}).json()
    assert [c["id"] for c in order["chapters"]] == [two["id"], one["id"]]
    text = client.get(f"{base}/{one['id']}").json()["text"]
    split = client.post(f"{base}/{one['id']}/split", json={"at": text.index("By morning"), "title": "Morning"}).json()
    assert [c["title"] for c in split["chapters"]] == ["Chapter 2: Departure", "Chapter 1: Arrival", "Morning"]
    merged = client.post(f"{base}/{one['id']}/merge-next").json()
    assert len(merged["chapters"]) == 2
    assert "Morning\n\nBy morning the snow" in client.get(f"{base}/{one['id']}").json()["text"]
    client.post(base, json={"title": "Opening credits", "text": "Hello.", "credits": True, "position": 0})
    assert client.get(f"/api/projects/{pid}").json()["chapters"][0]["title"] == "Opening credits"


def test_delete_can_be_undone(client, import_text):
    pid = import_text()["id"]
    assert client.delete(f"/api/projects/{pid}?forever=true").status_code == 404  # must be deleted once first
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get("/api/projects").json() == []
    assert client.post(f"/api/projects/{pid}/restore").status_code == 200
    client.delete(f"/api/projects/{pid}")
    folder = client.app.state.storage.config.project_dir(pid)
    assert folder.exists()
    assert client.delete(f"/api/projects/{pid}?forever=true").status_code == 204
    assert not folder.exists()


def test_other_websites_cannot_use_the_api(client, import_text):
    import_text()
    assert client.get("/api/projects", headers={"Host": "evil.example"}).status_code == 403
    assert client.post("/api/projects", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/health", headers={"Origin": "http://localhost:5174"}).status_code == 200


def test_bad_input_is_explained(client, import_text):
    project = import_text()
    response = client.post("/api/projects", files={"file": ("a.pdf", b"nope")})
    assert response.status_code == 400 and "isn't a PDF" in response.json()["detail"]
    settings = {**project["settings"], "narration": {"voice": "nowhere:x"}}
    assert client.patch(f"/api/projects/{project['id']}", json={"settings": settings}).status_code == 400
    settings["narration"] = {"voice": "fake:one", "rate": 900}
    assert client.patch(f"/api/projects/{project['id']}", json={"settings": settings}).status_code == 422
    assert client.put(f"/api/projects/{project['id']}/assets/intro", files={"file": ("a.mp3", b"nope")}).status_code == 400
    assert client.put(f"/api/projects/{project['id']}/assets/cover", files={"file": ("a.png", b"nope")}).status_code == 400
    assert client.get("/api/nothing").json()["detail"]


def test_settings_cannot_point_assets_at_other_files(client, import_text):
    project = import_text()
    changed = change_settings(client, project, assets={"cover": "../../secret"})
    assert changed["settings"]["assets"] == {}


def test_old_audiobooks_are_brought_in(make_client, config):
    old = config.legacy_output_dir
    old.mkdir()
    legacy_id = "12345678-1234-1234-1234-123456789012"
    ffmpeg.run(["-f", "lavfi", "-i", "sine=duration=2:r=24000", old / "one.mp3"])
    (old / f"{legacy_id}.json").write_text(json.dumps({
        "id": legacy_id, "title": "Old book", "voice": "en-US-GuyNeural", "created_at": "2026-01-01T00:00:00+00:00",
        "chapters": [{"title": "Chapter 1", "text": "Chapter 1\nHello.", "status": "completed",
                      "audio_filename": "one.mp3"}]}), encoding="utf-8")
    from sonora.legacy import import_legacy
    storage = Storage(config)
    assert import_legacy(storage) == 1
    assert import_legacy(storage) == 0
    with make_client() as client:
        project = client.get(f"/api/projects/{client.get('/api/projects').json()[0]['id']}").json()
        assert project["title"] == "Old book" and project["chapters"][0]["state"] == "ready"
        change_settings(client, project, rights="own")
        job = client.post(f"/api/projects/{project['id']}/export", json={"formats": ["mp3"]}).json()
        assert wait_for_job(client, job["id"])["status"] == "done"
    assert (old / "one.mp3").is_file()


def test_defaults_are_valid():
    assert ProjectSettings().narration.voice.startswith("edge:")


def test_smaller_files(client, import_text):
    project = change_settings(client, import_text("Chapter 1\n\n" + "The snow fell on the quiet road all night long. " * 40), rights="own")
    pid = project["id"]
    narrate(client, pid)
    sizes = {}
    for size in ("best", "smallest"):
        change_settings(client, client.get(f"/api/projects/{pid}").json(), size=size)
        job = client.post(f"/api/projects/{pid}/export", json={"formats": ["m4b", "mp3", "chapters_mp3"]}).json()
        assert wait_for_job(client, job["id"])["status"] == "done"
        files = client.get(f"/api/projects/{pid}/exports").json()["audio"]["files"]
        sizes[size] = {f["name"].split(".")[-1] if "/" not in f["name"] else "store": f["bytes"] for f in files if "jpg" not in f["name"]}
    assert sizes["smallest"]["mp3"] < sizes["best"]["mp3"] * 0.7 and sizes["smallest"]["m4b"] < sizes["best"]["m4b"]
    assert sizes["smallest"]["store"] == sizes["best"]["store"]  # stores refuse less than 192k


def test_a_cancelled_narration_keeps_what_is_finished(client, import_text, provider):
    text = "\n\n".join(f"Chapter {n}: Part {n}\n\nThis is what happened in part {n} of the story." for n in range(1, 7))
    project = import_text(text)
    provider.fail_times = {"part 5": 999}
    done = narrate(client, project["id"])
    assert done["status"] == "failed"
    states = [c["state"] for c in client.get(f"/api/projects/{project['id']}").json()["chapters"]]
    assert states == ["ready"] * 4 + ["none"] + ["ready"]
