import array
import io
import math
import threading
import time
import wave

import pytest
from fastapi.testclient import TestClient

from sonora.api.app import create_app
from sonora.config import Config
from sonora.tts.base import Capabilities, Mark, Speech, TTSError, TTSProvider, Voice
from sonora.tts.engine import SpeechEngine


class FakeProvider(TTSProvider):
    """Speaks in tones, at about 60 characters a second, and fails on request."""

    id = "fake"
    label = "Test voices"
    capabilities = Capabilities(rate=True, pitch=True, offline=True, sentence_times=True)
    concurrency = 3

    def __init__(self):
        self.calls = []
        self.fail_times = {}  # text fragment -> failures left
        self.error = TTSError("The test voice failed.")
        self.volume = {}  # voice -> loudness, 1 when missing
        self.gate = None  # when set, speaking waits for it

    def voices(self):
        return [Voice("fake:one", "One", "en-US", "English", "Female", "fake"),
                Voice("fake:two", "Two", "en-GB", "English", "Male", "fake")]

    def speak(self, text, voice, rate=0, pitch=0):
        self.calls.append((text, voice))
        if self.gate:
            self.gate.wait(10)
        for fragment, left in self.fail_times.items():
            if fragment in text and left > 0:
                self.fail_times[fragment] -= 1
                raise self.error
        frequency = 220 if voice == "one" else 330
        length = max(0.2, len(text) / 60)
        tone = array.array("h", (int(9000 * self.volume.get(voice, 1) * math.sin(i * math.tau * frequency / 16000) *
                                     (0.6 + 0.4 * math.sin(i / 900))) for i in range(int(length * 16000))))
        quiet = array.array("h", [0]) * 4800  # engines pad their speech with silence
        output = io.BytesIO()
        with wave.open(output, "wb") as target:
            target.setnchannels(1)
            target.setsampwidth(2)
            target.setframerate(16000)
            target.writeframes((quiet + tone + quiet).tobytes())
        return Speech(output.getvalue(), "wav", [Mark(0.3, 0.3 + length, text)])


@pytest.fixture(autouse=True)
def no_painting_tools(tmp_path, monkeypatch):
    """The painting tools are far too large for the tests, and the person's own copy must stay untouched."""
    monkeypatch.setenv("SONORA_PAINTING_DIR", str(tmp_path / "painting"))
    monkeypatch.delenv("SONORA_PAINTER", raising=False)
    monkeypatch.delenv("SONORA_READER", raising=False)


@pytest.fixture
def config(tmp_path):
    return Config(data_dir=tmp_path / "data", legacy_output_dir=tmp_path / "output", frontend_dir=tmp_path / "none")


@pytest.fixture
def provider():
    return FakeProvider()


@pytest.fixture
def make_client(config, provider):
    """Start the app. Call it again on the same data to simulate a restart."""
    def make():
        engine = SpeechEngine(config, [provider]) if config.create_folders() is None else None
        engine.retry_delay = 0.01
        return TestClient(create_app(config, engine))
    return make


@pytest.fixture
def client(make_client):
    with make_client() as client:
        yield client


BOOK = """Chapter 1: Arrival

The train came in late. Nobody was waiting on the platform.

"You came," said Anna.

* * *

By morning the snow had stopped.

Chapter 2: Departure

They left before anyone woke. The road was long and white.
"""


@pytest.fixture
def import_text(client):
    def run(text=BOOK, name="The Winter Road.txt"):
        response = client.post("/api/projects", files={"file": (name, text.encode())}, data={"voice": "fake:one"})
        assert response.status_code == 201, response.text
        return response.json()
    return run


def wait_for_job(client, job_id, statuses=("done", "failed", "cancelled"), timeout=60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        job = next(j for j in client.get("/api/jobs").json() if j["id"] == job_id)
        if job["status"] in statuses:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job still {job['status']}: {job['message']}")


def new_gate():
    return threading.Event()
