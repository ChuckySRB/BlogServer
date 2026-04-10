"""Environment-driven configuration for the Flask app."""

from __future__ import annotations

import os
from pathlib import Path


def _bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _csv_env(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


class Config:
    """Base configuration loaded from environment variables."""

    DATABASE_URL = os.environ.get(
        "DATABASE_URL", "sqlite:////app/data/blogs.db"
    )
    CONTENT_DIR = Path(os.environ.get("CONTENT_DIR", "/app/data/content"))
    SYNC_TOKEN = os.environ.get("SYNC_TOKEN", "change-me")
    ALLOWED_ORIGINS = _csv_env("ALLOWED_ORIGINS", ["http://localhost:4200"])
    SCAN_ON_STARTUP = _bool_env("SCAN_ON_STARTUP", True)
