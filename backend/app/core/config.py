from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    PROJECT_NAME: str = "LeetSync Pro API"
    VERSION: str = "1.0.0"

    # GitHub
    GITHUB_TOKEN: Optional[str] = None
    GITHUB_REPO: Optional[str] = None  # Format: "username/repo"

    # LeetCode (optional — for Bulk Sync)
    LEETCODE_SESSION: Optional[str] = None

    DASHBOARD_TOKEN: Optional[str] = None
    DASHBOARD_ORIGIN: Optional[str] = None

    # Storage
    DATABASE_URL: Optional[str] = None
    DATA_DIR: str = "data"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
