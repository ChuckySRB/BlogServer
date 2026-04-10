"""Integration tests for the Flask API."""

from __future__ import annotations

from pathlib import Path


def test_list_blogs_returns_sample(client):
    resp = client.get("/api/blogs")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data) == 1
    entry = data[0]
    assert entry["slug"] == "sample-blog"
    assert entry["tags"] == ["ai", "python"]
    assert entry["app_hooks"] == ["main-blog", "portfolio"]
    assert set(entry["languages"]) == {"en", "sr"}
    assert entry["translated_by_ai"] == {"en": False, "sr": True}
    assert "ETag" in resp.headers


def test_list_blogs_filters_by_tag(client):
    assert len(client.get("/api/blogs?tag=ai").get_json()) == 1
    assert len(client.get("/api/blogs?tag=missing").get_json()) == 0


def test_list_blogs_filters_by_app_hook(client):
    assert len(client.get("/api/blogs?app_hook=portfolio").get_json()) == 1
    assert len(client.get("/api/blogs?app_hook=none").get_json()) == 0


def test_list_blogs_304_on_matching_etag(client):
    first = client.get("/api/blogs")
    etag = first.headers["ETag"]
    second = client.get("/api/blogs", headers={"If-None-Match": etag})
    assert second.status_code == 304
    assert second.data == b""


def test_get_blog_increments_view_count(client):
    first = client.get("/api/blogs/sample-blog?lang=en")
    assert first.status_code == 200
    payload = first.get_json()
    assert payload["slug"] == "sample-blog"
    assert payload["title"] == "Sample Blog"
    assert "content_md" in payload
    assert "![](images/hero.webp)" in payload["content_md"]
    assert payload["view_count"] == 1

    second = client.get("/api/blogs/sample-blog?lang=en")
    assert second.get_json()["view_count"] == 2


def test_get_blog_defaults_to_english(client):
    resp = client.get("/api/blogs/sample-blog")
    assert resp.status_code == 200
    assert resp.get_json()["lang"] == "en"


def test_get_blog_returns_serbian_when_requested(client):
    resp = client.get("/api/blogs/sample-blog?lang=sr")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["lang"] == "sr"
    assert data["title"] == "Пример блога"


def test_get_blog_404_for_unknown_slug(client):
    resp = client.get("/api/blogs/nope")
    assert resp.status_code == 404


def test_get_blog_404_for_unknown_lang(client):
    resp = client.get("/api/blogs/sample-blog?lang=de")
    assert resp.status_code == 404


def test_views_endpoint_returns_map(client):
    client.get("/api/blogs/sample-blog?lang=en")
    client.get("/api/blogs/sample-blog?lang=en")
    resp = client.get("/api/blogs/views")
    assert resp.status_code == 200
    assert resp.get_json() == {"sample-blog": 2}


def test_views_endpoint_supports_304(client):
    first = client.get("/api/blogs/views")
    second = client.get(
        "/api/blogs/views", headers={"If-None-Match": first.headers["ETag"]}
    )
    assert second.status_code == 304


def test_sync_requires_token(client):
    resp = client.post("/api/blogs/sync")
    assert resp.status_code == 401

    resp = client.post("/api/blogs/sync", headers={"X-Sync-Token": "wrong"})
    assert resp.status_code == 401


def test_get_blog_image_returns_bytes(client):
    resp = client.get("/api/blogs/sample-blog/images/hero.webp")
    assert resp.status_code == 200
    # Fixture contents are "fake-image-bytes\n" — just confirm we got them.
    assert b"fake-image-bytes" in resp.data
    # send_from_directory infers the content-type from the extension.
    assert "image/webp" in resp.headers.get("Content-Type", "")


def test_get_blog_image_404_unknown_slug(client):
    resp = client.get("/api/blogs/does-not-exist/images/hero.webp")
    assert resp.status_code == 404


def test_get_blog_image_404_unknown_file(client):
    resp = client.get("/api/blogs/sample-blog/images/missing.png")
    assert resp.status_code == 404


def test_get_blog_image_rejects_path_traversal(client):
    # ..%2F => ../ — try to escape the images folder into the blog root
    # and grab en.md. send_from_directory's safe_join must reject it.
    resp = client.get("/api/blogs/sample-blog/images/..%2Fen.md")
    assert resp.status_code == 404


def test_get_blog_image_works_when_slug_differs_from_folder(client, content_dir: Path):
    """Custom slug in frontmatter must still resolve images via folder_name."""
    new_dir = content_dir / "weird-folder-name"
    (new_dir / "images").mkdir(parents=True)
    (new_dir / "images" / "pic.webp").write_bytes(b"custom-slug-image")
    (new_dir / "meta.yml").write_text(
        "slug: my-custom-slug\n"
        "date_posted: 2026-04-13\n"
        "head_image: images/pic.webp\n"
        "tags: [demo]\n"
        "app_hooks: [main-blog]\n"
        "title:\n  en: \"Custom Slug\"\n"
        "description:\n  en: \"Slug does not match folder\"\n"
        "translated_by_ai:\n  en: false\n",
        encoding="utf-8",
    )
    (new_dir / "en.md").write_text("# Custom\n", encoding="utf-8")

    sync = client.post("/api/blogs/sync", headers={"X-Sync-Token": "test-token"})
    assert sync.status_code == 200
    assert sync.get_json()["added"] == 1

    resp = client.get("/api/blogs/my-custom-slug/images/pic.webp")
    assert resp.status_code == 200
    assert resp.data == b"custom-slug-image"


def test_sync_picks_up_new_blog(client, content_dir: Path):
    new_dir = content_dir / "fresh-post"
    new_dir.mkdir()
    (new_dir / "meta.yml").write_text(
        "slug: fresh-post\n"
        "date_posted: 2026-04-12\n"
        "tags: [news]\n"
        "app_hooks: [main-blog]\n"
        "title:\n  en: \"Fresh Post\"\n"
        "description:\n  en: \"Brand new\"\n"
        "translated_by_ai:\n  en: false\n",
        encoding="utf-8",
    )
    (new_dir / "en.md").write_text("# Fresh\n", encoding="utf-8")

    resp = client.post("/api/blogs/sync", headers={"X-Sync-Token": "test-token"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["added"] == 1

    listing = client.get("/api/blogs").get_json()
    slugs = {b["slug"] for b in listing}
    assert slugs == {"sample-blog", "fresh-post"}
