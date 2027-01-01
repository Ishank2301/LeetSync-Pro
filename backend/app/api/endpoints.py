import secrets
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, ConfigDict, Field

from app.models.schemas import SubmissionData, SyncResponse, BulkSyncRequest, BulkSyncResponse
from app.services.github_service import GithubService
from app.services.categorizer import CategorizerService
from app.services.stats_service import StatsService
from app.services.bulk_sync_service import BulkSyncService, ProviderFailure
from app.core.config import settings

router = APIRouter()
stats_service = StatsService()


def owner(authorization: str = Header(default="")):
    token = settings.DASHBOARD_TOKEN
    if not token or len(token) < 32:
        raise HTTPException(503, "Set DASHBOARD_TOKEN on the server first.")
    if not secrets.compare_digest(authorization.encode(), ("Bearer " + token).encode()):
        raise HTTPException(401, "Enter a valid owner access token.")


private = APIRouter(dependencies=[Depends(owner)])


class Practice(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    difficulty: Literal["Easy", "Medium", "Hard"]
    language: str = Field(min_length=1, max_length=50)
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Review(BaseModel):
    status: Optional[Literal["Solved", "Review", "Mastered"]] = None
    isFavorite: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=10000)
    timeComplexity: Optional[str] = Field(None, max_length=200)
    spaceComplexity: Optional[str] = Field(None, max_length=200)
    model_config = ConfigDict(extra="forbid")


@router.get("/health")
def health():
    try:
        stats_service.ready()
    except Exception:
        raise HTTPException(503, "Database unavailable")
    if len(settings.DASHBOARD_TOKEN or "") < 32:
        raise HTTPException(503, "Dashboard access is not configured")
    return {"status": "ok", "database": "ok", "engine": stats_service.engine, "version": settings.VERSION}


@private.get("/stats")
def get_stats():
    return {**stats_service.get_stats(), "repository": settings.GITHUB_REPO,
            "bulk_enabled": bool(settings.GITHUB_REPO and settings.GITHUB_TOKEN and settings.LEETCODE_SESSION)}


@private.post("/practice", status_code=201)
def practice(data: Practice):
    category = CategorizerService.categorize(data.title, "", [])
    return stats_service.record_submission(data.title, data.difficulty, category, data.language)


@private.patch("/practice/{record_id}")
def edit(record_id: str, data: Review):
    result = stats_service.update(record_id, data.model_dump(exclude_none=True))
    if result is None:
        raise HTTPException(404, "No such submission")
    return result


@private.delete("/practice/{record_id}")
def remove(record_id: str):
    if not stats_service.delete(record_id):
        raise HTTPException(404, "No such submission")
    return {"status": "ok"}


@private.post("/submission", response_model=SyncResponse)
def handle_submission(data: SubmissionData):
    if not (settings.GITHUB_REPO and settings.GITHUB_TOKEN):
        raise HTTPException(503, "GitHub synchronization is not configured")
    category = CategorizerService.categorize(data.title, data.code, data.tags or [])
    try:
        gh_url = GithubService().push_submission(
            data.title, data.code, data.language, data.difficulty, category, data.url, data.tags
        )
    except Exception as exc:
        raise HTTPException(502, "GitHub synchronization failed") from exc
    stats_service.record_submission(data.title, data.difficulty, category, data.language, gh_url)
    return SyncResponse(status="success", message="Synced to GitHub", category=category, github_url=gh_url)


@private.post("/bulk-sync", response_model=BulkSyncResponse)
async def bulk_sync(request: BulkSyncRequest):
    if not (settings.LEETCODE_SESSION and settings.GITHUB_REPO and settings.GITHUB_TOKEN):
        raise HTTPException(503, "Bulk synchronization is not configured")
    try:
        result = await BulkSyncService().run(limit=request.limit)
        return BulkSyncResponse(status="completed", **result)
    except ProviderFailure as exc:
        raise HTTPException(429 if str(exc) == "rate_limited" else 502, str(exc)) from None
    except Exception as exc:
        raise HTTPException(502, "Bulk synchronization failed") from exc


@private.delete("/stats/reset")
def reset_stats():
    stats_service.reset()
    return {"status": "ok"}


router.include_router(private)
