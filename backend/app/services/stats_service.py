"""Single-owner PostgreSQL or local SQLite store. Connections never cross threads or requests."""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from app.core.config import settings


class StatsService:
    def __init__(self):
        self.pg = bool(settings.DATABASE_URL)
        self.engine = "postgresql" if self.pg else "sqlite"
        self.initialized = False
        if self.pg:
            return
        if os.getenv("VERCEL"):
            raise RuntimeError("Production requires DATABASE_URL")
        root = Path(settings.DATA_DIR)
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "leetsync.sqlite3"
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS submissions (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            # Import existing local stats once, including after a process restart.
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                legacy = root / "stats.json"
                if legacy.exists():
                    for row in json.loads(legacy.read_text(encoding="utf8"))["history"]:
                        self._insert(db, row)
                db.execute("PRAGMA user_version = 1")

    @contextmanager
    def connection(self):
        if self.pg:
            import psycopg
            with psycopg.connect(settings.DATABASE_URL, connect_timeout=10, prepare_threshold=None) as db:
                if not self.initialized:
                    db.execute("SELECT pg_advisory_xact_lock(864131)")
                    db.execute("CREATE TABLE IF NOT EXISTS submissions ("
                               "position BIGSERIAL PRIMARY KEY, id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL)")
                    db.commit()
                    self.initialized = True
                yield db
            return
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def _insert(self, db, payload):
        row = {"status": "Solved", **payload, "id": str(uuid4())}
        slots = "%s, %s" if self.pg else "?, ?"
        db.execute(f"INSERT INTO submissions (id, payload) VALUES ({slots})", (row["id"], json.dumps(row)))
        return row

    def record_submission(self, title, difficulty, category, language="Unknown", github_url=""):
        with self.connection() as db:
            return self._insert(db, dict(
                title=title, difficulty=difficulty, category=category,
                language=language, github_url=github_url,
                synced_at=datetime.now(timezone.utc).isoformat(),
            ))

    def update(self, record_id, changes):
        with self.connection() as db:
            if not self.pg:
                db.execute("BEGIN IMMEDIATE")
            query = ("SELECT payload FROM submissions WHERE id = %s FOR UPDATE" if self.pg
                     else "SELECT payload FROM submissions WHERE id = ?")
            stored = db.execute(query, (record_id,)).fetchone()
            if not stored:
                return None
            updated = {**json.loads(stored[0]), **changes}
            query = ("UPDATE submissions SET payload = %s WHERE id = %s" if self.pg
                     else "UPDATE submissions SET payload = ? WHERE id = ?")
            db.execute(query, (json.dumps(updated), record_id))
            return updated

    def delete(self, record_id):
        with self.connection() as db:
            query = "DELETE FROM submissions WHERE id = %s" if self.pg else "DELETE FROM submissions WHERE id = ?"
            return db.execute(query, (record_id,)).rowcount

    def get_stats(self):
        with self.connection() as db:
            order = "position" if self.pg else "rowid"
            rows = [json.loads(row[0]) for row in db.execute(f"SELECT payload FROM submissions ORDER BY {order} DESC")]
        unique = {item["title"]: item for item in reversed(rows)}
        return dict(
            total=len(unique), history=rows, solved_titles=list(unique),
            difficulty=Counter(r["difficulty"] for r in unique.values()),
            categories=Counter(r["category"] for r in unique.values()),
            languages=Counter(r["language"] for r in unique.values()),
        )

    def reset(self):
        with self.connection() as db:
            db.execute("DELETE FROM submissions")

    def ready(self):
        with self.connection() as db:
            db.execute("SELECT 1 FROM submissions LIMIT 1")
