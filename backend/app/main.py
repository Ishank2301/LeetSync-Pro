from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.endpoints import router
from app.core.config import settings

app = FastAPI(title=settings.PROJECT_NAME, version=settings.VERSION)
if settings.DASHBOARD_ORIGIN:
    app.add_middleware(
        CORSMiddleware, allow_origins=[settings.DASHBOARD_ORIGIN.rstrip("/")],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )


@app.middleware("http")
async def private_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


app.include_router(router, prefix="/api/v1")
frontend = Path(__file__).resolve().parents[2] / "dist"
if (frontend / "index.html").is_file():
    app.mount("/", StaticFiles(directory=str(frontend), html=True))
