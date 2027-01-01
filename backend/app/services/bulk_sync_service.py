"""
BulkSyncService
───────────────
Queries the LeetCode GraphQL API using the user's session cookie to
fetch recent accepted submissions and push them all to GitHub.

Requirements:
  - LEETCODE_SESSION set in .env
  - httpx installed (already in requirements.txt)

Rate limits:
  - GitHub allows ~5 000 authenticated requests/hour → safely handles large backlogs.
  - LeetCode's GQL endpoint is undocumented; we add a small delay between
    submission detail fetches to avoid triggering bot-detection.
"""

import asyncio
import logging
from typing import Any
from json import JSONDecodeError
from hashlib import sha256

import httpx

from app.core.config import settings
from app.services.categorizer import CategorizerService
from app.services.github_service import GithubService, LANG_NORMALIZE, EXT_MAP, _build_file_header
from app.services.stats_service import StatsService

logger = logging.getLogger(__name__)

LEETCODE_GQL = "https://leetcode.com/graphql"

# GraphQL queries ──────────────────────────────────────────────────────────────

RECENT_SUBMISSIONS_QUERY = """
query recentAcSubmissions($username: String!, $limit: Int!) {
  recentAcSubmissionList(username: $username, limit: $limit) {
    id
    title
    titleSlug
    timestamp
    lang
  }
}
"""

SUBMISSION_DETAIL_QUERY = """
query submissionDetails($id: Int!) {
  submissionDetails(id: $id) {
    id
    code
    lang
    question {
      title
      difficulty
      topicTags { name }
    }
  }
}
"""

PROFILE_QUERY = """
query globalData {
  userStatus {
    username
  }
}
"""

# ──────────────────────────────────────────────────────────────────────────────


class ProviderFailure(Exception):
    pass


class BulkSyncService:
    def __init__(self):
        if not settings.LEETCODE_SESSION:
            raise RuntimeError(
                "LEETCODE_SESSION is not set. Add it to your .env file. "
                "Find it in browser DevTools → Application → Cookies → leetcode.com"
            )
        self._cookies = {"LEETCODE_SESSION": settings.LEETCODE_SESSION}
        self._headers = {
            "Content-Type": "application/json",
            "Referer": "https://leetcode.com",
        }
        self.github_svc = GithubService()
        self.stats_svc = StatsService()
        self.categorizer = CategorizerService()

    async def _gql(
        self, client: httpx.AsyncClient, query: str, variables: dict
    ) -> dict:
        resp = await client.post(
            LEETCODE_GQL,
            json={"query": query, "variables": variables},
            cookies=self._cookies,
            headers={**self._headers, "x-csrftoken": self._get_csrf_token()},
            timeout=15,
        )
        if resp.status_code in (401, 403):
            raise ProviderFailure("session_expired")
        if resp.status_code == 429:
            raise ProviderFailure("rate_limited")
        if not resp.is_success:
            raise ProviderFailure("provider_unavailable")
        try:
            data = resp.json()
        except (JSONDecodeError, UnicodeDecodeError):
            raise ProviderFailure("invalid_response") from None
        if not isinstance(data, dict):
            raise ProviderFailure("invalid_response")
        for error in data.get("errors") or []:
            code = str((error.get("extensions") or {}).get("code", "")) if isinstance(error, dict) else ""
            if code in ("UNAUTHENTICATED", "FORBIDDEN"):
                raise ProviderFailure("session_expired")
            if code in ("RATE_LIMITED", "TOO_MANY_REQUESTS"):
                raise ProviderFailure("rate_limited")
            raise ProviderFailure("no_detail" if query == SUBMISSION_DETAIL_QUERY else "provider_error")
        if not isinstance(data.get("data"), dict):
            raise ProviderFailure("invalid_response")
        return data["data"]

    def _import(self, provider_id, title, slug, detail):
        if not detail or not detail.get("code") or not detail.get("question"):
            raise ProviderFailure("no_detail")
        if str(detail.get("id")) != provider_id:
            raise ProviderFailure("invalid_response")
        question, language, code = detail["question"], detail["lang"], detail["code"]
        difficulty = question["difficulty"]
        tags = [tag["name"] for tag in question.get("topicTags") or []]
        category = self.categorizer.categorize(title, code, tags)
        language_key = language.lower().strip()
        ext = EXT_MAP.get(LANG_NORMALIZE.get(language_key, language_key), "txt")
        path = f"solutions/attempts/{provider_id}.{ext}"
        url = f"https://leetcode.com/problems/{slug}/"
        content = _build_file_header(title, difficulty, url, ext) + code
        target = f"{settings.GITHUB_REPO}/{path}:{sha256(content.encode()).hexdigest()}"
        if not self.stats_svc.begin_import(provider_id, target):
            return None
        link, revision = self.github_svc.reconcile_attempt(path, content, provider_id)
        if self.stats_svc.finish_import(provider_id, target, revision, title=title, difficulty=difficulty,
                                        category=category, language=language, github_url=link):
            return link

    def _get_csrf_token(self) -> str:
        """Extract CSRF token from session cookie or return empty string."""
        # LeetCode's CSRF token is often embedded in the session cookie
        # For now, return empty string and rely on session auth
        return "unknown"

    async def run(self, limit: int = 20) -> dict[str, Any]:
        results = []
        async with httpx.AsyncClient() as client:
            profile = await self._gql(client, PROFILE_QUERY, {})
            username = (profile.get("userStatus") or {}).get("username")
            if not username:
                raise ProviderFailure("session_expired")
            recent = await self._gql(client, RECENT_SUBMISSIONS_QUERY, {"username": username, "limit": limit})
            submissions = recent.get("recentAcSubmissionList")
            if not isinstance(submissions, list):
                raise ProviderFailure("invalid_response")
            for index, sub in enumerate(submissions):
                if index:
                    await asyncio.sleep(1.5)
                title = ""
                try:
                    sub_id = int(sub["id"])
                    title = sub["title"]
                    response = await self._gql(client, SUBMISSION_DETAIL_QUERY, {"id": sub_id})
                    link = await asyncio.to_thread(self._import, str(sub_id), title, sub["titleSlug"],
                                                   response.get("submissionDetails"))
                    if link:
                        results.append(dict(title=title, status="synced", github_url=link))
                    else:
                        results.append(dict(title=title, status="skipped", reason="already_synced"))
                except ProviderFailure as exc:
                    reason = str(exc)
                    status = "skipped" if reason == "no_detail" else "error"
                    results.append(dict(title=title, status=status, reason=reason))
                    if reason in ("session_expired", "rate_limited"):
                        break
                except Exception:
                    logger.warning("Submission import failed")
                    results.append(dict(title=title, status="error", reason="import_failed"))
        return dict(synced=sum(r["status"] == "synced" for r in results),
                    skipped=sum(r["status"] == "skipped" for r in results),
                    errors=sum(r["status"] == "error" for r in results), details=results)
