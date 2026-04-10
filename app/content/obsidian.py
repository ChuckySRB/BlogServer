"""Normalize Obsidian wiki-style links to standard markdown.

Content is authored in Obsidian, which uses:

- ``![[file.png]]`` and ``![[images/file.png]]`` for embedded images
- ``[[Other Note]]`` / ``[[Other Note|Label]]`` for internal links

The loader calls :func:`normalize` once at sync time and stores the
rewritten markdown in ``BlogTranslation.content_md`` so frontends can
treat posts as plain markdown.
"""

from __future__ import annotations

import re
import unicodedata

# ![[target|alt]] — embed. alt is discarded (frontends don't use it).
_EMBED_RE = re.compile(r"!\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")

# [[target|label]] or [[target]] — internal link.
_LINK_RE = re.compile(r"(?<!\!)\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


def slugify(value: str) -> str:
    """Best-effort slug: lowercase ASCII, non-alnum → dashes."""
    # Strip accents so "Мој блог" / "Café" become ASCII-ish.
    normalized = unicodedata.normalize("NFKD", value)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_only).strip("-")
    return cleaned.lower()


def _rewrite_embed(match: re.Match[str]) -> str:
    target = match.group(1).strip()
    # If the author wrote just "hero.webp", resolve it under images/.
    if "/" not in target:
        target = f"images/{target}"
    return f"![]({target})"


def _rewrite_link(match: re.Match[str]) -> str:
    target = match.group(1).strip()
    label = (match.group(2) or target).strip()
    slug = slugify(target)
    return f"[{label}](/blogs/{slug})"


def normalize(markdown: str) -> str:
    """Return ``markdown`` with Obsidian wiki-syntax rewritten."""
    if not markdown:
        return markdown
    step1 = _EMBED_RE.sub(_rewrite_embed, markdown)
    step2 = _LINK_RE.sub(_rewrite_link, step1)
    return step2
