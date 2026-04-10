# ChuckyLAB Blog Server

Small Flask + SQLite service that serves markdown blog posts to the
ChuckyLAB frontends. Content is authored in Obsidian as one folder per
blog, with per-language `.md` files. The service indexes that folder
into SQLite and exposes a tiny JSON API with ETag caching.

See `Architecture_plan.md` for the design rationale.

## Layout

```
data/
  blogs.db          # SQLite, created on first run
  content/          # blog source, one folder per blog
    <slug>/
      meta.yml      # optional; fallback is frontmatter in a .md file
      en.md
      sr.md
      images/
        hero.webp
```

Example `meta.yml`:

```yaml
slug: my-first-blog
date_posted: 2026-04-10
head_image: images/hero.webp
tags: [ai, python]
app_hooks: [main-blog, portfolio]
title:
  en: "My First Blog"
  sr: "Мој први блог"
description:
  en: "Short description"
  sr: "Кратак опис"
translated_by_ai:
  en: false
  sr: true
```

Obsidian wiki-style links (`![[hero.webp]]`, `[[Other Note]]`) are
normalized to standard markdown at sync time, so frontends receive
plain `.md`.

## Local development

```bash
python -m venv .venv
source .venv/Scripts/activate       # Windows bash
pip install -r requirements.txt
cp .env.example .env                 # edit as needed
export FLASK_APP=app
flask run
```

Run the tests:

```bash
pytest
```

## API

| Method | Path                                     | Notes                              |
| ------ | ---------------------------------------- | ---------------------------------- |
| GET    | `/api/blogs?app_hook=&tag=&lang=`        | list of blog shorts, ETag          |
| GET    | `/api/blogs/<slug>?lang=`                | full blog, increments view count   |
| GET    | `/api/blogs/views`                       | `{slug: view_count}`, ETag         |
| GET    | `/api/blogs/<slug>/images/<path>`        | serve static image bytes           |
| POST   | `/api/blogs/sync`                        | rescan content dir; `X-Sync-Token` |

## Docker

```bash
docker compose up --build
```

SQLite and content live in the mounted `./data` volume so restarts are
safe.
