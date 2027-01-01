"""Use a temporary app directory. No GitHub or LeetCode access."""
import os
import secrets
import tempfile
import unittest
from fastapi.testclient import TestClient

workspace = tempfile.TemporaryDirectory()
token = secrets.token_urlsafe(40)
os.environ.update(DATABASE_URL=os.getenv("LEETSYNC_TEST_DATABASE_URL",""), DATA_DIR=workspace.name, DASHBOARD_TOKEN=token,
                  GITHUB_TOKEN="", GITHUB_REPO="", LEETCODE_SESSION="")
from app.main import app
from app.services.stats_service import StatsService


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.client.headers.update({"Authorization": "Bearer " + token})
        StatsService().reset()

    def test_access(self):
        public = TestClient(app)
        self.assertEqual(public.get("/api/v1/health").json()["database"], "ok")
        self.assertEqual(public.get("/api/v1/stats").status_code, 401)
        self.assertEqual(public.delete("/api/v1/stats/reset").status_code, 401)
        self.assertEqual(self.client.post("/api/v1/bulk-sync", json={}).status_code, 503)

    def test_lifecycle(self):
        entry = dict(title="Binary Search", difficulty="Easy", language="Python")
        response = self.client.post("/api/v1/practice", json=entry)
        self.assertEqual(response.status_code, 201)
        path = "/api/v1/practice/" + response.json()["id"]
        self.assertEqual(self.client.patch(path, json={"notes": "check boundaries"}).status_code, 200)
        self.assertEqual(self.client.patch(path, json={"id": "other"}).status_code, 422)
        self.assertEqual(StatsService().get_stats()["history"][0]["notes"], "check boundaries")
        exported = self.client.get("/api/v1/stats").json()["history"]
        self.assertEqual([row["notes"] for row in exported], ["check boundaries"])
        self.assertEqual(self.client.delete(path).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/stats").json()["total"], 0)

    @unittest.skipIf(os.getenv("LEETSYNC_TEST_DATABASE_URL"), "SQLite-only file migration")
    def test_legacy_import_once(self):
        import json
        from pathlib import Path
        from app.core.config import settings
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as old, patch.object(settings, "DATA_DIR", old):
            entry = dict(title="Two Sum", difficulty="Easy", language="Python", category="Arrays")
            Path(old, "stats.json").write_text(json.dumps({"history": [entry]}))
            self.assertEqual(StatsService().get_stats()["total"], 1)
            self.assertEqual(len(StatsService().get_stats()["history"]), 1)
            StatsService().reset()
            self.assertEqual(StatsService().get_stats()["total"], 0)

    def test_validation(self):
        bad = dict(title=" ", difficulty="Other", language="Python")
        self.assertEqual(self.client.post("/api/v1/practice", json=bad).status_code, 422)


    def test_retry_after_remote_success_and_local_rollback(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from github import GithubException
        from app.core.config import settings
        from app.services.bulk_sync_service import BulkSyncService

        blobs = {}

        class Repo:
            def get_contents(self, path):
                if path not in blobs:
                    raise GithubException(404, {}, {})
                return blobs[path]

            def create_file(self, path, message, content):
                self_test.assertNotIn(path, blobs)
                blobs[path] = SimpleNamespace(content=True, decoded_content=content.encode(),
                                              sha="verified", html_url="https://example.org/" + path)
                return {"content": blobs[path]}

        self_test = self
        with patch.object(settings, "LEETCODE_SESSION", "test"), patch.object(settings, "GITHUB_REPO", "test/repo"), \
                patch("app.services.github_service.Github"):
            sync = BulkSyncService()
            sync.github_svc._repo = Repo()

            def submit(key):
                return sync._import(key, "Two Sum", "two-sum", {
                    "id": key, "code": "pass", "lang": "python3", "question": {"difficulty": "Easy"}
                })

            with patch.object(sync.stats_svc, "_insert", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    submit("1001")
            self.assertEqual(len(blobs), 1)
            self.assertEqual(StatsService().get_stats()["history"], [])
            self.assertTrue(submit("1001"))
            self.assertIsNone(submit("1001"))
            self.assertTrue(submit("1002"))
            sync.stats_svc.PAGE_SIZE = 1
            stats = sync.stats_svc.get_stats()
            self.assertEqual([r["provider_id"] for r in stats["history"]], ["1002", "1001"])
            self.assertEqual(stats["total"], 1)
            self.assertEqual(len(blobs), 2)
            self.assertTrue(all(r["revision"] == "verified" for r in stats["history"]))

    def test_provider_error_codes(self):
        import asyncio
        import httpx
        from unittest.mock import AsyncMock, patch
        from app.core.config import settings
        from app.services.bulk_sync_service import BulkSyncService, ProviderFailure, SUBMISSION_DETAIL_QUERY
        with patch.object(settings, "LEETCODE_SESSION", "test"), patch("app.services.github_service.Github"):
            sync = BulkSyncService()
            for status, content, reason in [(401, b"", "session_expired"), (429, b"", "rate_limited"),
                                            (200, b"not json", "invalid_response"),
                                            (200, b'{"errors":[{"message":"private"}]}', "no_detail")]:
                client = AsyncMock()
                client.post.return_value = httpx.Response(status, content=content)
                with self.assertRaisesRegex(ProviderFailure, "^" + reason + "$"):
                    asyncio.run(sync._gql(client, SUBMISSION_DETAIL_QUERY, {}))
