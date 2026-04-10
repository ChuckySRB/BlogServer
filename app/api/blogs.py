"""HTTP endpoints for the blog API."""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

from flask import Blueprint, abort, current_app, jsonify, request, send_from_directory
from sqlalchemy import select

from app import db
from app.caching import compute_etag, etag
from app.content import loader
from app.models import Blog, BlogAppHook, BlogTag, BlogTranslation

# Ensure common web image types resolve correctly on every platform.
# The stdlib mimetypes DB on Windows is missing webp and avif by default,
# which would otherwise cause Content-Type: application/octet-stream and
# break inline rendering in browsers.
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("image/svg+xml", ".svg")

bp = Blueprint("blogs", __name__)


def _pick_short_translation(
    blog: Blog, requested_lang: str | None
) -> BlogTranslation | None:
    """Pick ONE translation for the list view (title + description card).

    Rule: requested lang > English > first alphabetical.
    """
    if not blog.translations:
        return None
    if requested_lang:
        for tr in blog.translations:
            if tr.lang == requested_lang:
                return tr
        return None
    prefer_en = next((t for t in blog.translations if t.lang == "en"), None)
    if prefer_en is not None:
        return prefer_en
    return sorted(blog.translations, key=lambda t: t.lang)[0]


def _blog_short(blog: Blog, lang: str | None) -> dict[str, Any]:
    """Card-sized payload: single-language title/description for listings."""
    tr = _pick_short_translation(blog, lang)
    return {
        "slug": blog.slug,
        "date_posted": blog.date_posted.isoformat(),
        "head_image": blog.head_image,
        "tags": sorted(t.tag for t in blog.tags),
        "app_hooks": sorted(h.app_hook for h in blog.app_hooks),
        "languages": sorted(t.lang for t in blog.translations),
        "translated_by_ai": {t.lang: t.translated_by_ai for t in blog.translations},
        "view_count": blog.view_count,
        "title": tr.title if tr else None,
        "description": tr.description if tr else None,
        "lang": tr.lang if tr else None,
    }


def _blog_full(blog: Blog) -> dict[str, Any]:
    """Detail payload: every translation in one response.

    The frontend uses this to switch languages client-side without
    re-hitting the endpoint (which would double-count views).
    """
    return {
        "slug": blog.slug,
        "date_posted": blog.date_posted.isoformat(),
        "head_image": blog.head_image,
        "tags": sorted(t.tag for t in blog.tags),
        "app_hooks": sorted(h.app_hook for h in blog.app_hooks),
        "languages": sorted(t.lang for t in blog.translations),
        "view_count": blog.view_count,
        "translations": {
            tr.lang: {
                "title": tr.title,
                "description": tr.description,
                "content_md": tr.content_md,
                "md_path": tr.md_path,
                "translated_by_ai": tr.translated_by_ai,
            }
            for tr in blog.translations
        },
    }


def _blogs_etag() -> str:
    session = db.get_session()
    last_modified = loader.get_last_modified(session)
    return compute_etag(last_modified, request.query_string.decode("utf-8"))


def _views_etag() -> str:
    session = db.get_session()
    views_version = loader.get_views_version(session)
    last_modified = loader.get_last_modified(session)
    return compute_etag("views", views_version, last_modified)


@bp.get("/blogs")
@etag(_blogs_etag)
def list_blogs():
    session = db.get_session()
    app_hook = request.args.get("app_hook")
    tag = request.args.get("tag")
    lang = request.args.get("lang")

    stmt = select(Blog)
    if app_hook:
        stmt = stmt.join(BlogAppHook).where(BlogAppHook.app_hook == app_hook)
    if tag:
        stmt = stmt.join(BlogTag).where(BlogTag.tag == tag)

    blogs = session.scalars(stmt.order_by(Blog.date_posted.desc(), Blog.id.desc())).unique().all()

    if lang:
        blogs = [b for b in blogs if any(t.lang == lang for t in b.translations)]

    payload = [_blog_short(b, lang) for b in blogs]
    return jsonify(payload)


@bp.get("/blogs/views")
@etag(_views_etag)
def list_views():
    session = db.get_session()
    rows = session.execute(select(Blog.slug, Blog.view_count)).all()
    return jsonify({slug: views for slug, views in rows})


@bp.get("/blogs/<slug>")
def get_blog(slug: str):
    """Return the full blog with every translation in one payload.

    Increments view_count exactly once per call. The frontend should
    call this once per post visit and switch languages client-side
    from the ``translations`` map — repeat calls per language would
    inflate view counts.
    """
    session = db.get_session()
    blog = session.scalar(select(Blog).where(Blog.slug == slug))
    if blog is None:
        abort(404, description=f"blog not found: {slug}")
    if not blog.translations:
        abort(404, description=f"blog has no translations: {slug}")

    blog.view_count += 1
    loader.bump_views_version(session)
    session.commit()

    return jsonify(_blog_full(blog))


@bp.get("/blogs/<slug>/images/<path:filename>")
def get_blog_image(slug: str, filename: str):
    """Serve a static image file from a blog's images/ folder.

    Path traversal is prevented by ``send_from_directory``, which uses
    ``werkzeug.security.safe_join`` under the hood: any ``..`` segment
    or absolute path escape resolves to a 404.
    """
    session = db.get_session()
    blog = session.scalar(select(Blog).where(Blog.slug == slug))
    if blog is None:
        abort(404, description=f"blog not found: {slug}")

    content_dir = Path(current_app.config["CONTENT_DIR"]).resolve()
    images_dir = content_dir / blog.folder_name / "images"
    if not images_dir.is_dir():
        abort(404, description=f"no images folder for blog: {slug}")

    # max_age=3600: images rarely change; let browsers cache for an hour.
    return send_from_directory(images_dir, filename, max_age=3600)


@bp.post("/blogs/sync")
def sync_content():
    token = request.headers.get("X-Sync-Token", "")
    if not token or token != current_app.config["SYNC_TOKEN"]:
        abort(401, description="invalid sync token")

    session = db.get_session()
    result = loader.scan(current_app.config["CONTENT_DIR"], session)
    return jsonify(result.as_dict())


@bp.errorhandler(404)
def _not_found(err):
    return jsonify({"error": str(getattr(err, "description", "not found"))}), 404


@bp.errorhandler(401)
def _unauthorized(err):
    return jsonify({"error": str(getattr(err, "description", "unauthorized"))}), 401
