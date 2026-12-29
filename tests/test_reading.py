"""Reading scanned books, with and without the real recognition engine."""

import threading

import pymupdf
import pytest
from conftest import wait_for_job

from sonora.errors import SonoraError
from sonora.ingest import ocr
from sonora.jobs import reading

PAGES = [["Chapter 1", "The train came in late."], ["Chapter 2", "Nobody was waiting on the platform."]]


def scan(pages=PAGES):
    """A PDF whose pages are only pictures of text."""
    scanned = pymupdf.open()
    for lines in pages:
        document = pymupdf.open()
        typed = document.new_page()
        for row, text in enumerate(lines):
            typed.insert_text((72, 100 + row * 40), text, fontsize=20 if row == 0 else 13)
        page = scanned.new_page()
        page.insert_image(page.rect, pixmap=typed.get_pixmap(dpi=200))
    return scanned.tobytes()


@pytest.fixture
def pretend(monkeypatch):
    def read_pages(pdf, numbers, language, tessdata, work, cancel, progress):
        return {n: [{"text": text, "x0": 72, "x1": 300, "y0": 100 + i * 40, "y1": 112 + i * 40, "block": i,
                     "size": 12, "bold": False, "notes": []} for i, text in enumerate(PAGES[n - 1])] for n in numbers}
    monkeypatch.setattr(reading, "read_pages", read_pages)
    monkeypatch.setattr(reading, "fetch_language", lambda folder, code: None)


def add(client):
    response = client.post("/api/projects", files={"file": ("Old Book.pdf", scan())})
    assert response.status_code == 201, response.text
    return response.json()


def test_scanned_book_becomes_chapters(client, pretend):
    book = add(client)
    assert (book["scanned"], book["chapters"]) == (2, [])
    job = client.post(f"/api/projects/{book['id']}/read", json={"language": "hin"})
    assert job.status_code == 202, job.text
    assert wait_for_job(client, job.json()["id"])["status"] == "done"
    book = client.get(f"/api/projects/{book['id']}").json()
    assert [c["title"] for c in book["chapters"]] == ["Chapter 1", "Chapter 2"]
    assert (book["scanned"], book["language"]) == (0, "hi")
    assert client.post(f"/api/projects/{book['id']}/read", json={}).status_code == 409


def test_reading_never_replaces_edits(client, pretend):
    book = add(client)
    chapter = client.post(f"/api/projects/{book['id']}/chapters", json={"title": "Mine", "position": 0}).json()
    client.patch(f"/api/projects/{book['id']}/chapters/{chapter['id']}", json={"text": "My own words."})
    response = client.post(f"/api/projects/{book['id']}/read", json={})
    assert response.status_code == 409 and "Import the file again" in response.json()["detail"]
    assert len(client.get(f"/api/projects/{book['id']}").json()["chapters"]) == 1


def test_unknown_language_is_refused(client, pretend):
    assert client.post(f"/api/projects/{add(client)['id']}/read", json={"language": "../x"}).status_code == 422


def test_damaged_language_file_is_not_kept(tmp_path, monkeypatch):
    import io
    monkeypatch.setattr(ocr.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"wrong"))
    with pytest.raises(SonoraError, match="damaged"):
        ocr.fetch_language(tmp_path, "eng")
    assert not list(tmp_path.iterdir())


def test_real_engine_reads_and_continues(tmp_path):
    try:
        ocr.fetch_language(tmp_path / "data", "eng")
    except SonoraError as error:
        pytest.skip(error.message)
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(scan())
    done = []
    arguments = (pdf, [1, 2], "eng", tmp_path / "data", tmp_path / "work", threading.Event(), done.append)
    pages = ocr.read_pages(*arguments)
    assert [[line["text"] for line in pages[n]] for n in (1, 2)] == PAGES
    (tmp_path / "work" / "2.json").unlink()
    before = (tmp_path / "work" / "1.json").stat().st_mtime_ns
    assert ocr.read_pages(*arguments) == pages
    assert (tmp_path / "work" / "1.json").stat().st_mtime_ns == before


def test_a_lone_l_is_read_as_i():
    assert ocr.tidy("ek ke kk oe ok ae ok oe oe ook ok", "eng") == "* * *"
    assert ocr.tidy("no, no, I am at it as he is", "eng") == "no, no, I am at it as he is"
    assert ocr.tidy("Then ‘l think l am’ | said, all well", "eng") == "Then ‘I think I am’ I said, all well"
