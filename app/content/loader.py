"""Scan the content directory and reconcile it with the database.

The loader is idempotent. On each run it:

1. Walks every top-level folder under ``content_dir`` (each one is a blog).
2. Hashes the folder's files to detect changes cheaply.
3. Upserts :class:`Blog`, :class:`BlogTranslation`, :class:`BlogTag` and
   :class:`BlogAppHook` rows when the hash differs.
4. Deletes rows whose slug no longer exists on disk.
5. Bumps ``CollectionMeta.last_modified`` if anything changed, so the
   ETag helpers on the read endpoints invalidate correctly.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content.frontmatter import MetaError, load_meta
from app.content.obsidian import normalize
from app.models import Blog, BlogAppHook, BlogTag, BlogTranslation, CollectionMeta

log = logging.getLogger(__name__)


@dataclass
class ScanResult:
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0
    errors: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.errors is None:
            self.errors = []

    def as_dict(self) -> dict[str, object]:
        return {
            "added": self.added,
            "updated": self.updated,
            "removed": self.removed,
            "skipped": self.skipped,
            "errors": list(self.errors),
        }

    @property
    def changed(self) -> bool:
        return bool(self.added or self.updated or self.removed)


def _hash_blog_dir(blog_dir: Path) -> str:
    """Stable content hash over every file in the blog folder."""
    hasher = hashlib.sha256()
    files = sorted(p for p in blog_dir.rglob("*") if p.is_file())
    for file in files:
        rel = file.relative_to(blog_dir).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(file.read_bytes())
        hasher.update(b"\x00")
    return hasher.hexdigest()


def _folder_mtime(blog_dir: Path) -> datetime:
    latest = 0.0
    for file in blog_dir.rglob("*"):
        if file.is_file():
            mtime = file.stat().st_mtime
            if mtime > latest:
                latest = mtime
    if latest == 0.0:
        latest = blog_dir.stat().st_mtime
    return datetime.fromtimestamp(latest)


def _upsert_blog(session: Session, blog_dir: Path, existing: Blog | None) -> str:
    """Parse and upsert a single blog folder. Returns 'added' or 'updated'."""
    meta, lang_files, bodies = load_meta(blog_dir)
    content_hash = _hash_blog_dir(blog_dir)
    date_updated = _folder_mtime(blog_dir)

    if existing is None:
        blog = Blog(
            slug=meta.slug,
            folder_name=blog_dir.name,
            date_posted=meta.date_posted,
            date_updated=date_updated,
            head_image=meta.head_image,
            view_count=0,
            content_hash=content_hash,
        )
        session.add(blog)
        action = "added"
    else:
        blog = existing
        blog.folder_name = blog_dir.name
        blog.date_posted = meta.date_posted
        blog.date_updated = date_updated
        blog.head_image = meta.head_image
        blog.content_hash = content_hash
        # Wipe child collections; they get rebuilt below. Flush between
        # the deletes and the new inserts so unique constraints on
        # (blog_id, lang) don't trip when rows share the same key.
        blog.translations.clear()
        blog.tags.clear()
        blog.app_hooks.clear()
        session.flush()
        action = "updated"

    for tag in sorted(set(meta.tags)):
        blog.tags.append(BlogTag(tag=tag))
    for hook in sorted(set(meta.app_hooks)):
        blog.app_hooks.append(BlogAppHook(app_hook=hook))

    for lang, path in lang_files.items():
        body = bodies.get(lang, "")
        blog.translations.append(
            BlogTranslation(
                lang=lang,
                title=meta.titles.get(lang, meta.slug),
                description=meta.descriptions.get(lang, ""),
                translated_by_ai=meta.translated_by_ai.get(lang, False),
                md_path=path.name,
                content_md=normalize(body),
            )
        )

    return action


def _touch_last_modified(session: Session) -> None:
    value = datetime.now(timezone.utc).isoformat()
    row = session.get(CollectionMeta, "last_modified")
    if row is None:
        session.add(CollectionMeta(key="last_modified", value=value))
    else:
        row.value = value


def bump_views_version(session: Session) -> None:
    """Called by the API every time view_count increments."""
    row = session.get(CollectionMeta, "views_version")
    if row is None:
        session.add(CollectionMeta(key="views_version", value="1"))
        return
    try:
        current = int(row.value)
    except ValueError:
        current = 0
    row.value = str(current + 1)


def get_last_modified(session: Session) -> str:
    row = session.get(CollectionMeta, "last_modified")
    return row.value if row else "0"


def get_views_version(session: Session) -> str:
    row = session.get(CollectionMeta, "views_version")
    return row.value if row else "0"


def scan(content_dir: Path, session: Session) -> ScanResult:
    """Reconcile the DB with ``content_dir``. Commits on success."""
    result = ScanResult()
    content_dir = Path(content_dir)
    if not content_dir.exists():
        log.warning("content dir %s does not exist, skipping scan", content_dir)
        return result

    seen_slugs: set[str] = set()

    for entry in sorted(content_dir.iterdir()):
        if not entry.is_dir():
            continue

        try:
            # Peek at the slug cheaply: we have to parse to know it, so just parse.
            existing_for_folder = session.scalar(
                select(Blog).where(Blog.slug == entry.name)
            )
            # If the folder name doesn't match the real slug yet, _upsert_blog
            # will re-query by slug below. Use meta.slug as the source of truth.
            meta_peek, _, _ = load_meta(entry)
            seen_slugs.add(meta_peek.slug)

            existing = session.scalar(select(Blog).where(Blog.slug == meta_peek.slug))
            if existing is not None and existing.content_hash == _hash_blog_dir(entry):
                result.skipped += 1
                continue

            action = _upsert_blog(session, entry, existing)
            if action == "added":
                result.added += 1
            else:
                result.updated += 1

        except MetaError as exc:
            log.error("skipping %s: %s", entry, exc)
            result.errors.append(f"{entry.name}: {exc}")
        except Exception as exc:  # pragma: no cover - unexpected
            log.exception("failed to load %s", entry)
            result.errors.append(f"{entry.name}: {exc}")

    # Delete rows whose slug disappeared from disk.
    all_blogs = session.scalars(select(Blog)).all()
    for blog in all_blogs:
        if blog.slug not in seen_slugs:
            session.delete(blog)
            result.removed += 1

    if result.changed:
        _touch_last_modified(session)

    session.commit()
    return result
