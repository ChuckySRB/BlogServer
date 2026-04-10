"""Shared pytest fixtures.

These give every test a freshly-scanned in-memory SQLite plus a Flask
test client pointed at a temp copy of ``tests/fixtures/content``.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "content"


@pytest.fixture
def content_dir(tmp_path: Path) -> Path:
    """Return a fresh temp copy of the fixtures content tree."""
    dest = tmp_path / "content"
    shutil.copytree(FIXTURES, dest)
    return dest


@pytest.fixture
def app(content_dir: Path, tmp_path: Path):
    from app import create_app
    from app.config import Config

    class TestConfig(Config):
        DATABASE_URL = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
        CONTENT_DIR = content_dir
        SYNC_TOKEN = "test-token"
        ALLOWED_ORIGINS = ["http://localhost"]
        SCAN_ON_STARTUP = True

    flask_app = create_app(TestConfig)
    flask_app.config.update(TESTING=True)
    yield flask_app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def session(app):
    from app import db

    with app.app_context():
        yield db.get_session()
