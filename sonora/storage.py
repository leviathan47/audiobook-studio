"""SQLite storage for projects, chapters and jobs."""

import json
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import Config
from .errors import NotFound
from .settings import ChapterSettings, ProjectSettings

SCHEMA = """
CREATE TABLE projects (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    settings TEXT NOT NULL DEFAULT '{}',
    report TEXT NOT NULL DEFAULT '{}',
    legacy_id TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);
CREATE TABLE chapters (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    original_title TEXT NOT NULL,
    original_text TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'chapter',
    note TEXT NOT NULL DEFAULT '',
    included INTEGER NOT NULL DEFAULT 1,
    settings TEXT NOT NULL DEFAULT '{}',
    render TEXT,
    error TEXT,
    updated_at TEXT NOT NULL
);
CREATE INDEX chapters_by_project ON chapters(project_id, position);
CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    status TEXT NOT NULL,
    params TEXT NOT NULL DEFAULT '{}',
    progress REAL NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    error TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX jobs_by_status ON jobs(status, created_at);
"""

ACTIVE = ("queued", "running")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_id() -> str:
    return uuid.uuid4().hex


class Storage:
    def __init__(self, config: Config):
        self.config = config
        config.create_folders()
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.executescript("BEGIN;" + SCHEMA + "PRAGMA user_version=1; COMMIT;")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.config.database, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    # ---- projects ----

    @staticmethod
    def _project(row: sqlite3.Row) -> dict:
        project = dict(row)
        project["settings"] = ProjectSettings.model_validate_json(project["settings"])
        project["report"] = json.loads(project["report"])
        return project

    def create_project(self, *, title, author="", language="", source_name="", settings=None,
                       report=None, chapters=(), legacy_id=None, project_id=None, created_at=None) -> str:
        project_id = project_id or new_id()
        stamp = now()
        with self.connect() as db:
            db.execute(
                "INSERT INTO projects (id,title,author,language,source_name,settings,report,legacy_id,"
                "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (project_id, title, author, language, source_name,
                 (settings or ProjectSettings()).model_dump_json(),
                 json.dumps(report or {}, ensure_ascii=False), legacy_id, created_at or stamp, stamp),
            )
            for position, chapter in enumerate(chapters):
                self._insert_chapter(db, project_id, position, **chapter)
        return project_id

    def project(self, project_id: str, *, deleted: bool | None = False) -> dict:
        with self.connect() as db:
            row = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if row is None or (deleted is not None and bool(row["deleted_at"]) != deleted):
            raise NotFound("This project doesn't exist.")
        return self._project(row)

    def projects(self, *, deleted: bool = False) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                f"SELECT * FROM projects WHERE deleted_at IS {'NOT ' if deleted else ''}NULL "
                "ORDER BY updated_at DESC").fetchall()
        return [self._project(row) for row in rows]

    def update_project(self, project_id: str, **fields) -> None:
        if "settings" in fields:
            fields["settings"] = fields["settings"].model_dump_json()
        self._update("projects", project_id, {**fields, "updated_at": now()})

    def set_asset(self, project_id: str, slot: str, filename: str | None) -> str | None:
        """Point an asset slot at a file and return the name it replaced."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT settings FROM projects WHERE id=?", (project_id,)).fetchone()
            settings = ProjectSettings.model_validate_json(row["settings"])
            previous = settings.assets.pop(slot, None)
            if filename:
                settings.assets[slot] = filename
            db.execute("UPDATE projects SET settings=?, updated_at=? WHERE id=?",
                       (settings.model_dump_json(), now(), project_id))
        return previous

    def purge_project(self, project_id: str) -> None:
        self.project(project_id, deleted=True)
        with self.connect() as db:
            db.execute("DELETE FROM projects WHERE id=?", (project_id,))
        shutil.rmtree(self.config.project_dir(project_id), ignore_errors=True)

    def has_legacy(self, legacy_id: str) -> bool:
        with self.connect() as db:
            return db.execute("SELECT 1 FROM projects WHERE legacy_id=?", (legacy_id,)).fetchone() is not None

    # ---- chapters ----

    @staticmethod
    def _insert_chapter(db, project_id, position, *, title, text, kind="chapter", note="", included=True,
                        settings=None, render=None, original_title=None, original_text=None, id=None) -> str:
        chapter_id = id or new_id()
        db.execute(
            "INSERT INTO chapters (id,project_id,position,title,text,original_title,original_text,kind,note,"
            "included,settings,render,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (chapter_id, project_id, position, title, text,
             title if original_title is None else original_title,
             text if original_text is None else original_text, kind, note, int(included),
             (settings or ChapterSettings()).model_dump_json(), json.dumps(render) if render else None, now()),
        )
        return chapter_id

    @staticmethod
    def _chapter(row: sqlite3.Row) -> dict:
        chapter = dict(row)
        chapter["included"] = bool(chapter["included"])
        chapter["settings"] = ChapterSettings.model_validate_json(chapter["settings"])
        chapter["render"] = json.loads(chapter["render"]) if chapter["render"] else None
        return chapter

    def chapters(self, project_id: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM chapters WHERE project_id=? ORDER BY position", (project_id,)).fetchall()
        return [self._chapter(row) for row in rows]

    def chapter(self, project_id: str, chapter_id: str) -> dict:
        with self.connect() as db:
            row = db.execute("SELECT * FROM chapters WHERE id=? AND project_id=?", (chapter_id, project_id)).fetchone()
        if row is None:
            raise NotFound("This chapter doesn't exist any more.")
        return self._chapter(row)

    def update_chapter(self, chapter_id: str, **fields) -> None:
        if "settings" in fields:
            fields["settings"] = fields["settings"].model_dump_json()
        if "render" in fields:
            fields["render"] = json.dumps(fields["render"]) if fields["render"] else None
        if "included" in fields:
            fields["included"] = int(fields["included"])
        self._update("chapters", chapter_id, {**fields, "updated_at": now()})

    def add_chapter(self, project_id: str, position: int, **chapter) -> str:
        with self.connect() as db:
            db.execute("UPDATE chapters SET position=position+1 WHERE project_id=? AND position>=?",
                       (project_id, position))
            return self._insert_chapter(db, project_id, position, **chapter)

    def replace_chapters(self, project_id: str, chapters: list[dict], report: dict, language: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM chapters WHERE project_id=?", (project_id,))
            for position, chapter in enumerate(chapters):
                self._insert_chapter(db, project_id, position, **chapter)
            db.execute("UPDATE projects SET report=?, language=?, updated_at=? WHERE id=?",
                       (json.dumps(report, ensure_ascii=False), language, now(), project_id))

    def split_chapter(self, chapter: dict, first: str, second: str, second_title: str) -> str:
        with self.connect() as db:
            db.execute("UPDATE chapters SET position=position+1 WHERE project_id=? AND position>?",
                       (chapter["project_id"], chapter["position"]))
            db.execute("UPDATE chapters SET text=?, original_text=?, updated_at=? WHERE id=?",
                       (first, first, now(), chapter["id"]))
            return self._insert_chapter(db, chapter["project_id"], chapter["position"] + 1, title=second_title,
                                        text=second, included=chapter["included"], settings=chapter["settings"])

    def merge_chapters(self, first: dict, second: dict, text: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE chapters SET text=?, original_text=?, updated_at=? WHERE id=?",
                       (text, text, now(), first["id"]))
            db.execute("DELETE FROM chapters WHERE id=?", (second["id"],))

    def reorder(self, project_id: str, ids: list[str]) -> bool:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = {r["id"] for r in db.execute("SELECT id FROM chapters WHERE project_id=?", (project_id,))}
            if len(ids) != len(existing) or set(ids) != existing:
                return False
            db.executemany("UPDATE chapters SET position=? WHERE id=?", [(i, c) for i, c in enumerate(ids)])
        return True

    # ---- jobs ----

    @staticmethod
    def _job(row: sqlite3.Row) -> dict:
        job = dict(row)
        job["params"] = json.loads(job["params"])
        return job

    def create_job(self, project_id: str, type: str, params: dict) -> dict | None:
        """Queue a job. Returns None when the same kind is already active for the project."""
        job_id = new_id()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM jobs WHERE project_id=? AND type=? AND status IN ('queued','running')",
                          (project_id, type)).fetchone():
                return None
            db.execute("INSERT INTO jobs (id,project_id,type,status,params,created_at) VALUES (?,?,?,'queued',?,?)",
                       (job_id, project_id, type, json.dumps(params), now()))
        return self.job(job_id)

    def job(self, job_id: str) -> dict:
        with self.connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise NotFound("This job doesn't exist.")
        return self._job(row)

    def jobs(self, *, project_id: str | None = None, active: bool = False, limit: int = 60) -> list[dict]:
        where, args = ["p.deleted_at IS NULL"], []
        if project_id:
            where.append("j.project_id=?")
            args.append(project_id)
        if active:
            where.append("j.status IN ('queued','running')")
        with self.connect() as db:
            rows = db.execute(
                "SELECT j.*, p.title AS project_title FROM jobs j JOIN projects p ON p.id=j.project_id WHERE "
                + " AND ".join(where) + " ORDER BY j.created_at DESC LIMIT ?", (*args, limit)).fetchall()
        return [self._job(row) for row in rows]

    def claim_job(self, types: tuple[str, ...]) -> dict | None:
        marks = ",".join("?" * len(types))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                f"SELECT id FROM jobs WHERE status='queued' AND type IN ({marks}) ORDER BY created_at LIMIT 1",
                types).fetchone()
            if row is None:
                return None
            db.execute("UPDATE jobs SET status='running', attempts=attempts+1, started_at=?, error=NULL WHERE id=?",
                       (now(), row["id"]))
        return self.job(row["id"])

    def update_job(self, job_id: str, **fields) -> None:
        self._update("jobs", job_id, fields)

    def cancel_queued(self, job_id: str) -> bool:
        with self.connect() as db:
            return db.execute(
                "UPDATE jobs SET status='cancelled', finished_at=?, message='Cancelled before it started' "
                "WHERE id=? AND status='queued'", (now(), job_id)).rowcount == 1

    def recover_jobs(self, max_attempts: int = 3) -> int:
        """Put jobs that a crash or restart interrupted back in the queue."""
        with self.connect() as db:
            db.execute(
                "UPDATE jobs SET status='failed', finished_at=?, error='Sonora stopped unexpectedly several times "
                "during this job. Finished chapters are saved. Press Retry to continue.' "
                "WHERE status='running' AND attempts>=?", (now(), max_attempts))
            return db.execute("UPDATE jobs SET status='queued', message='Resuming after a restart' "
                              "WHERE status='running'").rowcount

    # ---- shared ----

    def _update(self, table: str, row_id: str, fields: dict) -> None:
        # Column names come from code, never from a request.
        columns = ", ".join(f"{name}=?" for name in fields)
        with self.connect() as db:
            db.execute(f"UPDATE {table} SET {columns} WHERE id=?", (*fields.values(), row_id))


def replace_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    source.replace(target)
