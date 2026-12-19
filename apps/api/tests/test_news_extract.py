"""Reading a news article's title and text out of its page, whatever site it's on."""

import pytest

from embr_api.library.extract import ExtractionError
from embr_api.news.extract import MAX_CHARACTERS, extract_article

WORDS = " ".join(["word"] * 100)


def _page(body: str, title: str = "Site title") -> str:
    return f"<html><head><title>{title}</title></head><body>{body}</body></html>"


def test_reads_the_article_and_not_the_menu() -> None:
    html = _page(
        "<nav><a>Home</a><a>Donate</a></nav>"
        f"<div><p>Sidebar text</p></div><article><h1>A new jar opener</h1><p>{WORDS}</p></article>"
    )

    article = extract_article(html)

    assert article.title == "A new jar opener"
    assert article.text.startswith("A new jar opener")
    assert "Donate" not in article.text
    assert "Sidebar" not in article.text


def test_falls_back_to_main() -> None:
    html = _page(f"<div>Outside</div><main><p>{WORDS}</p></main>")

    article = extract_article(html)

    assert "Outside" not in article.text
    assert article.text.startswith("word")


def test_falls_back_to_body_and_the_page_title() -> None:
    article = extract_article(_page(f"<p>{WORDS}</p>", title="Jar openers"))

    assert article.title == "Jar openers"
    assert article.text.startswith("word")


def test_drops_scripts_styles_and_page_parts() -> None:
    html = _page(
        "<article><header>Share this</header><script>steal()</script><style>p{}</style>"
        f"<p>{WORDS}</p><aside>Related</aside><form>Sign up</form><footer>Copyright</footer>"
        "</article>"
    )

    text = extract_article(html).text

    for left_out in ("Share this", "steal", "p{}", "Related", "Sign up", "Copyright"):
        assert left_out not in text


def test_keeps_paragraphs_on_their_own_lines() -> None:
    html = _page(f"<article><p>First   one.</p>\n\n<p>Second\none. {WORDS}</p></article>")

    lines = extract_article(html).text.splitlines()

    assert lines[0] == "First one."
    assert lines[1].startswith("Second one.")


def test_a_nearly_empty_page_raises() -> None:
    with pytest.raises(ExtractionError):
        extract_article(_page("<article><p>Page not found.</p></article>"))


def test_long_text_is_cut() -> None:
    html = _page(f"<article><p>{'word ' * 10_000}</p></article>")

    assert len(extract_article(html).text) == MAX_CHARACTERS


def test_bold_and_links_stay_inside_their_line() -> None:
    html = _page(f"<article><p>Try a <b>wide</b> <a href='/x'>grip</a>. {WORDS}</p></article>")

    assert extract_article(html).text.startswith("Try a wide grip.")


def test_comments_are_not_text() -> None:
    html = _page(f"<article><!-- secret note --><p>{WORDS}</p></article>")

    assert "secret" not in extract_article(html).text
