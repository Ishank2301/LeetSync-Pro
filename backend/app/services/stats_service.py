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


IMPORT_SCHEMA = """CREATE TABLE IF NOT EXISTS leetsync_imports (
    provider_id TEXT PRIMARY KEY, target TEXT NOT NULL, revision TEXT, record_id TEXT UNIQUE
)"""


class StatsService:
    PAGE_SIZE = 100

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
            db.execute(IMPORT_SCHEMA)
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
                    db.execute(IMPORT_SCHEMA)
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

    def begin_import(self, provider_id, target):
        """Commit the intent before contacting GitHub. Never store submission code."""
        with self.connection() as db:
            slot = "%s" if self.pg else "?"
            db.execute(f"INSERT INTO leetsync_imports (provider_id, target) VALUES ({slot}, {slot}) "
                       "ON CONFLICT(provider_id) DO NOTHING", (provider_id, target))
            existing, revision = db.execute(
                f"SELECT target, revision FROM leetsync_imports WHERE provider_id = {slot}",
                (provider_id,),
            ).fetchone()
            if existing != target:
                raise ValueError("Import target changed")
            return revision is None

    def finish_import(self, provider_id, target, revision, **entry):
        """Claim completion and add the history row atomically, even across workers."""
        with self.connection() as db:
            slot = "%s" if self.pg else "?"
            claimed = db.execute(
                f"UPDATE leetsync_imports SET revision = {slot} "
                f"WHERE provider_id = {slot} AND target = {slot} AND revision IS NULL",
                (revision, provider_id, target),
            )
            if not claimed.rowcount:
                return False
            row = self._insert(db, dict(**entry, provider_id=provider_id, revision=revision,
                                        synced_at=datetime.now(timezone.utc).isoformat()))
            db.execute(f"UPDATE leetsync_imports SET record_id = {slot} WHERE provider_id = {slot}",
                       (row["id"], provider_id))
            return True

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
            deleted = db.execute(query, (record_id,)).rowcount
            if deleted:
                slot = "%s" if self.pg else "?"
                db.execute(f"DELETE FROM leetsync_imports WHERE record_id = {slot}", (record_id,))
            return deleted

    def get_stats(self):
        with self.connection() as db:
            order = "position" if self.pg else "rowid"
            # Keep the existing full export contract, reading bounded keyset pages
            # from one snapshot so concurrent mutations cannot shift page boundaries.
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY" if self.pg else "BEGIN")
            rows = []
            before = None
            slot = "%s" if self.pg else "?"
            while True:
                where = "" if before is None else f"WHERE {order} < {slot}"
                page = db.execute(
                    f"SELECT {order}, payload FROM submissions {where} ORDER BY {order} DESC LIMIT {slot}",
                    (self.PAGE_SIZE,) if before is None else (before, self.PAGE_SIZE),
                ).fetchall()
                rows.extend(json.loads(payload) for _, payload in page)
                if len(page) < self.PAGE_SIZE:
                    break
                before = page[-1][0]
        unique = {item["title"]: item for item in reversed(rows)}
        return dict(
            total=len(unique), history=rows, solved_titles=list(unique),
            difficulty=Counter(r["difficulty"] for r in unique.values()),
            categories=Counter(r["category"] for r in unique.values()),
            languages=Counter(r["language"] for r in unique.values()),
        )

    def reset(self):
        with self.connection() as db:
            db.execute("DELETE FROM leetsync_imports")
            db.execute("DELETE FROM submissions")

    def ready(self):
        with self.connection() as db:
            db.execute("SELECT 1 FROM submissions LIMIT 1")
