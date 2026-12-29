import hashlib
import http.server
import io
import threading
import zipfile

import numpy as np
import pytest
from conftest import wait_for_job
from PIL import Image

from sonora.errors import SonoraError
from sonora.painting import living, painter, reader, scene, tools
from sonora.publishing import video
from test_production import change_settings, decoded_seconds, narrate, probe

RAW = {"chapter": 2, "title": "The platform.", "setting": "a snowy platform at night", "light": "one lamp is lit", "objects": "a suitcase",
       "figures": [{"who": "a man", "looks": "with a grey beard", "place": "on the left", "doing": "waiting."}]}


def picture():
    y, x = np.mgrid[0:90, 0:160]
    return Image.fromarray(np.stack([x + 60, y * 2, 200 - x], axis=2).astype(np.uint8)).resize((1024, 576))


def parts():
    depth = np.tile(np.linspace(0, 1, 64, dtype=np.float32)[:, None], (1, 96))
    return {"depth": depth, "leaves on tree branches": np.full((36, 64), 200, np.uint8)}


@pytest.fixture
def painted(monkeypatch):
    """The four models are replaced; everything around them is real."""
    seen = []
    choice = reader._scene(RAW, [{"title": "One"}, {"title": "Two"}])
    monkeypatch.setattr(tools, "status", lambda config: {"possible": True, "ready": True, "bytes": 0, "folder": "", "free_bytes": 1})
    monkeypatch.setattr(reader, "choose", lambda *args: [choice, {**choice, "title": "Another"}])
    monkeypatch.setattr(living, "study", lambda *args: parts())
    monkeypatch.setattr(video, "WIDTH", 320)
    monkeypatch.setattr(video, "HEIGHT", 180)

    def paint(config, description, figures, seed, target, cancel, progress, size=None):
        seen.append((description, figures, seed))
        progress(0.5, 3)
        picture().save(target)
    monkeypatch.setattr(painter, "paint", paint)
    return seen


def test_description_is_made_of_sentences():
    made = reader._scene(RAW, [{"title": "One"}, {"title": "Two"}])
    assert made == {"title": "The platform", "chapter": "Two", "figures": 1, "description": "A snowy platform at night. On the left, a man, "
                    "with a grey beard, waiting. A suitcase. One lamp is lit."}
    assert "Only this one figure" in painter.prompt(made["description"], 1)
    assert "Only" not in painter.prompt(made["description"], None)


def test_remarks_about_the_book_are_not_painted():
    assert reader._seen("no specific hair or clothes mentioned, in a simple dress, Fur not described.") == "in a simple dress"
    figure = {**RAW["figures"][0], "looks": "None mentioned"}
    made = reader._scene({**RAW, "figures": [figure]}, [], "The Road by A. Writer")
    assert made["description"].startswith("An illustration of The Road by A. Writer. A snowy") and "a man, waiting" in made["description"]


def test_every_chapter_is_shown_to_the_reader():
    chapters = [{"title": f"Part {n}", "text": f"Begin{n} " + "word " * 3000, "included": n != 3} for n in range(1, 91)]
    text = reader.passages(chapters)
    assert "[1] Part 1\n" in text and "[90] Part 90\n" in text and "Begin3 " not in text
    assert len(text) < reader.SPACE * 1.3


def test_the_loop_has_no_visible_seam():
    loop = living.Loop(picture(), parts(), 320, 180)
    first, second, last = (loop.frame(i).astype(int) for i in (0, 1, living.FRAMES - 1))
    half = loop.frame(living.FRAMES // 2).astype(int)
    assert abs(first - last).mean() < abs(first - second).mean() * 1.6 + 0.05
    assert abs(first - half).mean() > abs(first - last).mean()


def test_animation_from_the_book_to_the_video(client, import_text, painted):
    project = change_settings(client, import_text(), rights="public_domain")
    pid = project["id"]
    base = f"/api/projects/{pid}"
    done = wait_for_job(client, client.post(f"{base}/animate", json={}).json()["id"])
    assert done["status"] == "done", done["error"]
    state = client.get(f"{base}/scene").json()
    assert [c["title"] for c in state["choices"]] == ["The platform", "Another"] and len(state["paintings"]) == 1
    first = state["shown"]
    assert client.get(f"{base}/scene/{first}/preview.mp4").status_code == 200
    assert client.get(f"{base}/scene/{first}/scene.json").status_code == 404

    wish = {"title": "Mine", "description": "A red train in deep snow, seen from above."}
    wait_for_job(client, client.post(f"{base}/animate", json={"scene": wish}).json()["id"])
    state = client.get(f"{base}/scene").json()
    assert painted[1][:2] == (wish["description"], None) and painted[0][2] != painted[1][2]
    assert len(state["paintings"]) == 2 and state["shown"] != first  # the earlier one is kept
    assert client.put(f"{base}/scene/{first}").json()["shown"] == first
    left = client.delete(f"{base}/scene/{first}").json()
    assert [p["title"] for p in left["paintings"]] == ["Mine"] and left["shown"] == left["paintings"][0]["id"]

    narrate(client, pid)
    done = wait_for_job(client, client.post(f"{base}/publish", json={}).json()["id"])
    assert done["status"] == "done", done["error"]
    root = client.app.state.storage.config.project_dir(pid)
    log, length = probe(root / "exports" / "publish" / "video.mp4")
    assert "24 fps" in log and "320x180" in log
    assert decoded_seconds(root / "exports" / "publish" / "video.mp4") == pytest.approx(length, abs=0.2)
    assert not list(scene.folder(root).glob(".work-*"))


def test_nothing_is_downloaded_without_asking(client, import_text, monkeypatch):
    pid = import_text()["id"]
    have = {"possible": True, "ready": False, "bytes": 7, "folder": "", "free_bytes": 1}
    monkeypatch.setattr(tools, "status", lambda config: have)
    monkeypatch.setattr(tools, "install", lambda *args: pytest.fail("downloaded"))
    assert client.post(f"/api/projects/{pid}/animate", json={}).status_code == 409


def test_pieces_cover_the_whole_book_and_share_the_plain_ones():
    class Track:
        def __init__(self, start):
            self.start = start

    class Book:
        duration = 100.0
        tracks = [Track(0), Track(35)]
    pieces = video._pieces(Book)
    assert sum(count for count, _ in pieces) == 2401
    assert [[index for index, _ in titles] for _, titles in pieces] == [[0], [1], [1], [], [], []]
    assert pieces[1][1][0][1] == 15 and pieces[2][1][0][1] == -5


@pytest.fixture
def website():
    """A website that closes the connection early once, and can continue."""
    class Handler(http.server.BaseHTTPRequestHandler):
        files, asked = {}, []

        def do_GET(self):
            data, asked = self.files[self.path], self.headers.get("Range")
            self.asked.append(asked)
            start = int(asked[6:-1]) if asked else 0
            self.send_response(206 if asked else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            self.wfile.write(data[start:] if asked else data[: len(data) // 2])

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Handler.address = f"http://127.0.0.1:{server.server_port}"
    yield Handler
    server.shutdown()


def test_download_carries_on_and_is_checked(config, website, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w") as archive:
        archive.writestr("inside/sd-cli.exe", bytes(range(256)) * 9000)
    data = bundle.getvalue()
    website.files["/a.zip"] = data
    item = tools.Download("thing", "the thing", f"{website.address}/a.zip", hashlib.sha256(data).hexdigest(), len(data), "sd-cli.exe")
    stop = threading.Event()
    monkeypatch.setattr(stop, "wait", lambda seconds: False)
    tools.install(config, stop, lambda part, message: None, (item,))
    assert website.asked[0] is None and website.asked[1].startswith("bytes=")
    assert (config.painting_dir / "thing" / "inside" / "sd-cli.exe").is_file()
    wrong = tools.Download("other", "the other thing", item.url, "0" * 64, len(data), "sd-cli.exe")
    with pytest.raises(SonoraError, match="damaged"):
        tools.install(config, stop, lambda part, message: None, (wrong,))
    assert not (config.painting_dir / "other").exists()
