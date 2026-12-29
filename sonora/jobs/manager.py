"""Background jobs that survive restarts.

Job state lives in SQLite. Two lanes run side by side so that a long narration never blocks an export.
"""

import logging
import threading
import time

from ..errors import Cancelled, SonoraError
from ..storage import Storage, now

log = logging.getLogger("sonora.jobs")


class JobContext:
    """What a running job may do: report progress and notice that it was cancelled."""

    def __init__(self, storage: Storage, job: dict, cancel: threading.Event):
        self.storage = storage
        self.job = job
        self.project_id = job["project_id"]
        self.params = job["params"]
        self.cancel = cancel
        self._last = 0.0

    def check(self) -> None:
        if self.cancel.is_set():
            raise Cancelled

    def progress(self, fraction: float, message: str | None = None) -> None:
        self.check()
        moment = time.monotonic()
        if message is None and moment - self._last < 0.5:
            return
        self._last = moment
        fields = {"progress": round(max(0.0, min(1.0, fraction)), 4)}
        if message is not None:
            fields["message"] = message
        self.storage.update_job(self.job["id"], **fields)


class JobManager:
    """`handlers` maps a job type to a function taking a JobContext and returning a closing message."""

    def __init__(self, storage: Storage, handlers: dict, lanes: tuple[tuple[str, ...], ...]):
        self.storage = storage
        self.handlers = handlers
        self.lanes = lanes
        self._cancels: dict[str, threading.Event] = {}
        self._user_cancelled: set[str] = set()
        self._lock = threading.Lock()
        self._wake = [threading.Event() for _ in lanes]
        self._stopping = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        recovered = self.storage.recover_jobs()
        if recovered:
            log.info("jobs resumed after restart", extra={"count": recovered})
        for index, types in enumerate(self.lanes):
            thread = threading.Thread(target=self._loop, args=(types, self._wake[index]),
                                      name=f"jobs-{types[0]}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        """Interrupt running jobs. They stay marked as running and resume at the next start."""
        self._stopping.set()
        with self._lock:
            for event in self._cancels.values():
                event.set()
        for event in self._wake:
            event.set()
        for thread in self._threads:
            thread.join(timeout=15)

    def submit(self, project_id: str, type: str, params: dict) -> dict | None:
        job = self.storage.create_job(project_id, type, params)
        if job:
            log.info("job queued", extra={"job": job["id"], "type": type, "project": project_id})
            for event in self._wake:
                event.set()
        return job

    def cancel(self, job_id: str) -> None:
        if self.storage.cancel_queued(job_id):
            return
        with self._lock:
            event = self._cancels.get(job_id)
            if event:
                self._user_cancelled.add(job_id)
                event.set()

    def _loop(self, types: tuple[str, ...], wake: threading.Event) -> None:
        while not self._stopping.is_set():
            try:
                job = self.storage.claim_job(types)
            except Exception:
                log.exception("could not read the queue")
                job = None
            if job is None:
                wake.wait(5)
                wake.clear()
                continue
            self._run(job)

    def _run(self, job: dict) -> None:
        cancel = threading.Event()
        with self._lock:
            self._cancels[job["id"]] = cancel
            if self._stopping.is_set():
                cancel.set()
        details = {"job": job["id"], "type": job["type"], "project": job["project_id"]}
        log.info("job started", extra=details)
        outcome = {}
        try:
            message = self.handlers[job["type"]](JobContext(self.storage, job, cancel))
            outcome = {"status": "done", "progress": 1, "message": message or "Finished", "error": None}
        except Cancelled:
            if job["id"] in self._user_cancelled:
                outcome = {"status": "cancelled", "message": "Cancelled. Finished work is saved.", "error": None}
        except SonoraError as error:
            outcome = {"status": "failed", "error": error.message}
        except Exception:
            log.exception("job crashed", extra=details)
            outcome = {"status": "failed", "error": "Something unexpected went wrong. "
                                                    "The details are in the log file in Sonora's data folder."}
        finally:
            with self._lock:
                self._cancels.pop(job["id"], None)
                self._user_cancelled.discard(job["id"])
        if outcome:  # nothing to record when the app is closing: the job resumes next time
            log.info("job finished", extra={**details, "outcome": outcome["status"], "error": outcome.get("error")})
            self.storage.update_job(job["id"], finished_at=now(), **outcome)
