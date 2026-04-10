"""Parse blog metadata from ``meta.yml`` or fallback frontmatter.

Both shapes are supported:

1. ``meta.yml`` next to the language files — preferred for multi-lang blogs
2. YAML frontmatter in the first ``<lang>.md`` file — fine for single-lang blogs

The output is a normalized :class:`BlogMeta` dataclass so the loader
doesn't have to care which source was used.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import frontmatter
import yaml

_LANG_FILE_RE = re.compile(r"^([a-z]{2})\.md$")


@dataclass
class BlogMeta:
    slug: str
    date_posted: date
    head_image: str | None
    tags: list[str]
    app_hooks: list[str]
    titles: dict[str, str] = field(default_factory=dict)
    descriptions: dict[str, str] = field(default_factory=dict)
    translated_by_ai: dict[str, bool] = field(default_factory=dict)


class MetaError(ValueError):
    """Raised when a blog folder has unusable metadata."""


def discover_language_files(blog_dir: Path) -> dict[str, Path]:
    """Return ``{lang: path}`` for every ``<lang>.md`` file in the folder."""
    result: dict[str, Path] = {}
    for entry in sorted(blog_dir.iterdir()):
        if not entry.is_file():
            continue
        match = _LANG_FILE_RE.match(entry.name)
        if match:
            result[match.group(1)] = entry
    return result


def _coerce_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise MetaError(f"date_posted must be a date, got {value!r}")


def _coerce_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    raise MetaError(f"expected list of strings, got {value!r}")


def _coerce_lang_map(value: Any, *, kind: str) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return {str(k): v for k, v in value.items()}
    raise MetaError(f"{kind} must be a mapping of lang -> value, got {value!r}")


def _build_meta(raw: dict[str, Any], blog_dir: Path, lang_files: dict[str, Path]) -> BlogMeta:
    if "date_posted" not in raw:
        raise MetaError(f"{blog_dir}: missing date_posted")

    slug = str(raw.get("slug") or blog_dir.name)
    date_posted = _coerce_date(raw["date_posted"])
    head_image = raw.get("head_image")
    head_image = str(head_image) if head_image is not None else None

    tags = _coerce_str_list(raw.get("tags"))
    app_hooks = _coerce_str_list(raw.get("app_hooks"))

    titles_raw = raw.get("title")
    descriptions_raw = raw.get("description")
    ai_raw = raw.get("translated_by_ai")

    # Single-lang shorthand: title: "My post" with exactly one .md file.
    if isinstance(titles_raw, str):
        if len(lang_files) != 1:
            raise MetaError(
                f"{blog_dir}: scalar title requires exactly one language file, "
                f"found {sorted(lang_files)}"
            )
        only_lang = next(iter(lang_files))
        titles = {only_lang: titles_raw}
    else:
        titles = {k: str(v) for k, v in _coerce_lang_map(titles_raw, kind="title").items()}

    if isinstance(descriptions_raw, str):
        only_lang = next(iter(lang_files))
        descriptions = {only_lang: descriptions_raw}
    else:
        descriptions = {
            k: str(v) for k, v in _coerce_lang_map(descriptions_raw, kind="description").items()
        }

    if isinstance(ai_raw, bool):
        only_lang = next(iter(lang_files))
        translated_by_ai = {only_lang: ai_raw}
    else:
        translated_by_ai = {
            k: bool(v)
            for k, v in _coerce_lang_map(ai_raw, kind="translated_by_ai").items()
        }

    # Sanity: every language file should have at least a title.
    for lang in lang_files:
        if lang not in titles:
            raise MetaError(f"{blog_dir}: missing title for lang {lang!r}")

    return BlogMeta(
        slug=slug,
        date_posted=date_posted,
        head_image=head_image,
        tags=tags,
        app_hooks=app_hooks,
        titles=titles,
        descriptions=descriptions,
        translated_by_ai=translated_by_ai,
    )


def load_meta(blog_dir: Path) -> tuple[BlogMeta, dict[str, Path], dict[str, str]]:
    """Load metadata and raw markdown bodies for a blog folder.

    Returns ``(meta, lang_files, bodies)`` where ``bodies[lang]`` is the
    raw markdown body (frontmatter stripped if present).
    """
    lang_files = discover_language_files(blog_dir)
    if not lang_files:
        raise MetaError(f"{blog_dir}: no <lang>.md files found")

    meta_yml = blog_dir / "meta.yml"
    bodies: dict[str, str] = {}

    if meta_yml.exists():
        raw = yaml.safe_load(meta_yml.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise MetaError(f"{meta_yml}: must be a YAML mapping")
        for lang, path in lang_files.items():
            post = frontmatter.loads(path.read_text(encoding="utf-8"))
            bodies[lang] = post.content
    else:
        # Fallback: use frontmatter from the alphabetically first file.
        first_lang = next(iter(lang_files))
        first_post = frontmatter.loads(lang_files[first_lang].read_text(encoding="utf-8"))
        raw = dict(first_post.metadata or {})
        bodies[first_lang] = first_post.content
        for lang, path in lang_files.items():
            if lang == first_lang:
                continue
            post = frontmatter.loads(path.read_text(encoding="utf-8"))
            bodies[lang] = post.content

    meta = _build_meta(raw, blog_dir, lang_files)
    return meta, lang_files, bodies
