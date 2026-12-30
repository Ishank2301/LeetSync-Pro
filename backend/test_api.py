"""Use a temporary app directory. No GitHub or LeetCode access."""
import os
import secrets
import tempfile
import unittest
from fastapi.testclient import TestClient

workspace = tempfile.TemporaryDirectory()
token = secrets.token_urlsafe(40)
os.environ.update(DATABASE_URL="", DATA_DIR=workspace.name, DASHBOARD_TOKEN=token,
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
        self.assertEqual(self.client.delete(path).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/stats").json()["total"], 0)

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
