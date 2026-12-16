import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


class ReviewConflict(Exception):
    """Another session saved a newer revision."""


class MeetingLibrary:
    def __init__(self, path=None):
        default = Path(__file__).resolve().parents[1] / ".meetmind" / "meetings.sqlite3"
        self.path = Path(path or os.getenv("MEETMIND_DB_PATH", default))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS meetings (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL,
                    transcript TEXT NOT NULL, draft TEXT NOT NULL, review TEXT,
                    revision INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS recordings (
                    meeting_id TEXT PRIMARY KEY REFERENCES meetings(id) ON DELETE CASCADE,
                    mime TEXT NOT NULL, content BLOB NOT NULL
                );
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self, title, source, transcript, draft, recording=None):
        meeting_id = uuid4().hex
        with self.connection() as db:
            db.execute(
                "INSERT INTO meetings (id, title, source, transcript, draft) VALUES (?, ?, ?, ?, ?)",
                (meeting_id, title, source, transcript, json.dumps(draft)),
            )
            if recording is not None:
                mime, content = recording
                db.execute("INSERT INTO recordings VALUES (?, ?, ?)", (meeting_id, mime, content))
        return meeting_id

    def list(self):
        with self.connection() as db:
            return db.execute(
                "SELECT id, title, created_at FROM meetings ORDER BY rowid DESC"
            ).fetchall()

    def load(self, meeting_id):
        with self.connection() as db:
            row = db.execute(
                """SELECT meetings.*, EXISTS (
                    SELECT 1 FROM recordings WHERE meeting_id = meetings.id
                ) AS has_recording FROM meetings WHERE id = ?""",
                (meeting_id,),
            ).fetchone()
        meeting = dict(row)
        meeting["draft"] = json.loads(meeting["draft"])
        meeting["review"] = json.loads(meeting["review"]) if meeting["review"] else None
        return meeting

    def recording(self, meeting_id):
        with self.connection() as db:
            row = db.execute(
                "SELECT mime, content FROM recordings WHERE meeting_id = ?", (meeting_id,)
            ).fetchone()
        return (row["mime"], row["content"]) if row else None

    def save_review(self, meeting_id, review, revision):
        with self.connection() as db:
            result = db.execute(
                """UPDATE meetings SET review = ?, revision = revision + 1
                WHERE id = ? AND revision = ?""",
                (json.dumps(review), meeting_id, revision),
            )
            if result.rowcount != 1:
                raise ReviewConflict("This meeting was updated in another tab. Reload the saved review.")
