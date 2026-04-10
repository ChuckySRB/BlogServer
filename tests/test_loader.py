"""Tests for the content loader."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from sqlalchemy import select

from app import db
from app.content import loader
from app.models import Blog, BlogTranslation


def _reload(content_dir: Path, session):
    return loader.scan(content_dir, session)


def test_initial_scan_loads_sample_blog(app, content_dir):
    with app.app_context():
        session = db.get_session()
        blog = session.scalar(select(Blog).where(Blog.slug == "sample-blog"))
        assert blog is not None
        assert blog.head_image == "images/hero.webp"
        assert {t.tag for t in blog.tags} == {"ai", "python"}
        assert {h.app_hook for h in blog.app_hooks} == {"main-blog", "portfolio"}
        assert {t.lang for t in blog.translations} == {"en", "sr"}

        en = next(t for t in blog.translations if t.lang == "en")
        sr = next(t for t in blog.translations if t.lang == "sr")
        assert en.title == "Sample Blog"
        assert en.translated_by_ai is False
        assert sr.translated_by_ai is True
        # Obsidian embed should be normalized by the loader.
        assert "![](images/hero.webp)" in en.content_md
        assert "[[hero.webp]]" not in en.content_md


def test_noop_scan_skips_unchanged(app, content_dir):
    with app.app_context():
        session = db.get_session()
        result = _reload(content_dir, session)
        assert result.added == 0
        assert result.updated == 0
        assert result.removed == 0
        assert result.skipped >= 1


def test_edit_detected_as_update(app, content_dir):
    with app.app_context():
        session = db.get_session()
        en_path = content_dir / "sample-blog" / "en.md"
        time.sleep(0.01)  # ensure mtime + hash differ on fast filesystems
        en_path.write_text(en_path.read_text(encoding="utf-8") + "\n\nExtra line.\n", encoding="utf-8")

        result = _reload(content_dir, session)
        assert result.updated == 1
        assert result.added == 0
        assert result.removed == 0

        en = session.scalar(
            select(BlogTranslation).where(BlogTranslation.lang == "en")
        )
        assert "Extra line." in en.content_md


def test_removed_folder_is_deleted(app, content_dir):
    with app.app_context():
        session = db.get_session()
        shutil.rmtree(content_dir / "sample-blog")

        result = _reload(content_dir, session)
        assert result.removed == 1
        assert session.scalar(select(Blog)) is None


def test_added_folder_is_picked_up(app, content_dir):
    with app.app_context():
        session = db.get_session()
        new_dir = content_dir / "second-post"
        new_dir.mkdir()
        (new_dir / "meta.yml").write_text(
            "slug: second-post\n"
            "date_posted: 2026-04-11\n"
            "tags: [news]\n"
            "app_hooks: [main-blog]\n"
            "title:\n  en: \"Second Post\"\n"
            "description:\n  en: \"Hello\"\n"
            "translated_by_ai:\n  en: false\n",
            encoding="utf-8",
        )
        (new_dir / "en.md").write_text("# Second\n\nBody.\n", encoding="utf-8")

        result = _reload(content_dir, session)
        assert result.added == 1
        assert session.scalar(select(Blog).where(Blog.slug == "second-post")) is not None
