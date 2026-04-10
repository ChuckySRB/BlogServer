## Description

Pravimo jedan od kljucnih delova ChuckyLab architecture,  database blogova, sa serverom koji provajduje blogove mojim sajtovima koji ih koriste (pojedinacni sajtovi koji imaju blogove, ali i globalni blogs sajt koji ima sve blogove), i [localhost](http://localhost) stranicom preko koje se mogu sa kucnog racunara ulogovati i dodati blogove po potrebi (ako ne lokalna stranica mozda neki drugi sistem dodavanja blogova, recimo da stranice mogu biti povezane na Obsidian beleske pa se tako sinhronizovati u databazu). Blogovi se cuvaju kao .md fajlovi koji se na stranici koja ih trazi dalje prilagodjavaju stilu te stranice (boje, typing i ostale podesive komponente). Blog ima par komponenti, tagove, app_hooks, languages[eng, srb, …] (zavisi od bloga, neki su mozda samo na eng neki samo na srb), translated_by_ai (bool true, false - ovo sluzi da ako je neka od verzija prevoda prevedena preko ai ili je direkno moja verzija bloga). Od api poziva treba da ima:

- get_blog(blog_id) → returns full blog and increase total blog view count
- get_blogs(app_hook, tag) → return all blogs shorts where app_hooks ==app_hook, where tag in tags for tag in tags, if app_hook empty, return all, if tag empty return all), blog short is shorter version of blog, title, description, head_image, date_posted, …
- create_blog(blog) → for more safety reason this can be enabled from a local network only, and could be synched by github or some other way (since blogs will also have pictures it is important to keep check of image sizes and limitations if github is used to sync the blog storage, row .md files are not costly so they can be sinced by git)
- maybe some caching options, instead of get_blogs everytime, run it first time, save blogs in localstorage, then just send a local_storage_data_loaded to the back, if the date is bigger then last change to the blogs database, just return view counts, (since its the only variable thats changing constantly) to front telling them that the version they have is the sameon the back and that they dont need to reload. If they have late version, send them new one (this is just idea, idk how is this usally handaled in production, if you know suggest better idea or practice thats used usually)
- idk if anything else is needed, you can tell me if you think of something

Architecture:

- the front end of the main blogs app is in Angular and on it are shown all blogs, they are formated and styled when mds arrive. Rest of the front ends are different projects as well and they will be pulling one or some scope of blogs
- docker - the app will live on the linux server in my bedroom, it will be in docker container on that server, and will have open api for serving blogs as described above
- the database and language for backend have not been desided yet and are open for discusion, sugestions, and best practisess for this kind of app.

Ovo je solidan početak, hajde da prođemo kroz ključne odluke i moje sugestije.

## Backend & Database

Za ovaj use case, gde su blogovi essentially statički content (`.md` fajlovi + metadata), preporučujem **SQLite + Flask**. Evo zašto:

- Već znaš Flask, nema razloga uvoditi novi stack za relativno jednostavan servis
- SQLite je savršen za read-heavy workload sa retkim upisima — blog je upravo to
- Nema potrebe za Postgres/MySQL za ovo — SQLite živi kao fajl u Docker volume-u, zero maintenance
- Ako ikad preraste SQLite, migracija na Postgres je trivijalna sa SQLAlchemy

**Alternativa:** Ako hoćeš da budeš ambitious, možeš razmotriti čist file-based pristup (metadata u YAML frontmatter unutar `.md` fajlova, kao Hugo/Jekyll), ali onda gubiš query flexibility. SQLite ti daje best of both worlds — `.md` fajlovi na disku za content, SQLite za metadata i query.

## Data Model

```
Blog:
  id (uuid)
  slug (unique, URL-friendly)
  title (per language)
  description (per language)
  head_image_path
  date_posted
  date_updated
  tags[]
  app_hooks[]
  languages[]        # ["en", "sr"]
  translated_by_ai   # per language, ne globalno — preporučujem dict {"en": false, "sr": true}
  view_count
  md_path             # putanja do .md fajla per language
```

Napomena: `translated_by_ai` bi trebao biti **per language**, ne globalni bool. Npr. pišeš na srpskom, AI prevede na engleski — treba ti `{"sr": false, "en": true}`.

## Caching strategija

Tvoja ideja je u osnovi **conditional fetching** — to je standard i zove se `ETag` / `If-Modified-Since` pattern:

1. Backend drži `last_modified` timestamp na blog kolekciji
2. Frontend šalje `If-Modified-Since` header sa poslednjim timestamp-om
3. Backend vraća `304 Not Modified` (bez body-ja) ako nema promena, ili novi payload ako ima
4. View counts možeš odvojiti u zaseban lightweight endpoint (`GET /blogs/views`) koji vraća samo `{blog_id: count}` map

Ovo je čistije od tvoje localStorage ideje jer koristi HTTP standarde i radi out-of-the-box sa CDN-ovima ako ikad dodaš jedan. **Ne izmišljaj custom protokol kad HTTP već ima rešenje.**

## Blog kreiranje — Obsidian sync vs Local-only

Zaboravi localhost-only stranicu. Evo boljeg pristupa:

**Git-based workflow:**

1. Pišeš blogove u Obsidian (ili bilo kom editoru) kao `.md` fajlove sa YAML frontmatter za metadata
2. Push na privatni GitHub repo
3. GitHub webhook trigguje tvoj Flask servis da pull-uje nove/izmenjene fajlove i updatuje SQLite

Ovo ti daje: version control, backup, pisanje sa bilo kog uređaja koji ima git, i ne moraš praviti admin UI. Za slike — drži ih u istom repo-u u `images/` folderu, i postavi git LFS ako pređu ~100MB ukupno.

**Frontmatter primer:**

```yaml
---
slug: my-first-blog
title:
  en: "My First Blog"
  sr: "Мој први блог"
translated_by_ai:
  en: false
  sr: false
tags: [ai, python]
app_hooks: [main-blog, portfolio]
head_image: images/first-blog-hero.webp
date_posted: 2026-04-10
---
# Content here in specific language file...
```

## API dizajn

```
GET  /api/blogs?app_hook=x&tag=y&lang=en    → lista blog short-ova
GET  /api/blogs/:slug?lang=en               → full blog (increments view)
GET  /api/blogs/views                        → samo view counts (lightweight)
POST /api/blogs/sync                         → webhook endpoint za GitHub
```

Koristi `slug` umesto `id` u URL-ovima — bolje za SEO i čitljivost.

## Šta ti nedostaje

- **Image processing pipeline** — kad se blog kreira, automatski generiši thumbnail i WebP verzije slika. Pillow + Flask je dovoljno.
- **RSS feed** — trivijalno za dodati, a korisno ako želiš da ljudi prate blogove
- **Rate limiting** na view count increment — da ne inflacija brojeva od botova
- **Markdown rendering** — odluči da li frontend ili backend renderuje `.md` u HTML. Preporuka: backend šalje sirovi `.md`, frontend renderuje sa svojom temom (kao što si i planirao). Koristi `marked` ili `markdown-it` na Angular strani.

## Docker setup

```
chuckylab-blog/
├── docker-compose.yml
├── flask-api/
│   ├── Dockerfile
│   ├── app.py
│   └── ...
├── data/
│   ├── blogs.db        # SQLite, Docker volume
│   └── content/        # .md fajlovi + slike, Docker volume
```

Jedan kontejner za Flask (sa Gunicorn), volumes za podatke. Jednostavno.

---

Ukratko: **Flask + SQLite + Git-based content management + ETag caching**. Nemoj overengineer-ovati — ovo je content serving servis, ne real-time app. Šta misliš, ima li nešto gde se ne slažeš ili hoćeš da produbimo?