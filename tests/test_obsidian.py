from app.content.obsidian import normalize, slugify


def test_normalizes_bare_image_embed():
    assert normalize("![[hero.webp]]") == "![](images/hero.webp)"


def test_keeps_explicit_image_path():
    assert normalize("![[images/hero.webp]]") == "![](images/hero.webp)"


def test_embed_alt_text_is_dropped():
    assert normalize("![[hero.webp|Hero]]") == "![](images/hero.webp)"


def test_rewrites_internal_link():
    assert normalize("[[Other Note]]") == "[Other Note](/blogs/other-note)"


def test_rewrites_internal_link_with_label():
    assert (
        normalize("[[Other Note|click here]]")
        == "[click here](/blogs/other-note)"
    )


def test_plain_markdown_passes_through():
    src = "# Heading\n\nSome **bold** text and a [real link](https://example.com)."
    assert normalize(src) == src


def test_slugify_strips_accents_and_non_alnum():
    assert slugify("Мој први блог!") == ""  # cyrillic strips to empty
    assert slugify("Café Latte") == "cafe-latte"
    assert slugify("  Hello   World ") == "hello-world"
