"""Reading a guide page's main text, section by section, from its HTML.

The HTML here is short and made up, but shaped like the real NIAMS and
MedlinePlus pages, so no test needs the internet.
"""

import pytest

from embr_api.library.extract import ExtractedPage, ExtractionError, Section, extract_page

NIAMS_PAGE = """
<html><body>
<nav><ul><li>Menu item</li></ul></nav>
<main>
  <h1 itemprop="name"><span>Rheumatoid Arthritis</span></h1>
  <p>Intro.</p>
  <h2>Overview of&nbsp;Rheumatoid Arthritis</h2>
  <p>A.</p>
  <h3>What happens?</h3>
  <ul><li>B</li></ul>
  <h4>Learn About Research</h4>
  <ul><li>A link to research</li></ul>
  <h2>Hidden after the links</h2>
  <p>Should not be read.</p>
</main>
</body></html>
"""

MEDLINEPLUS_PAGE = """
<html><body>
<h1 itemprop="name" class="with-also">
    Rheumatoid Arthritis
</h1>
<h3>Basics</h3>
<h2>Summary</h2>
<div id="topic-summary" class="syndicate">
  <p>Opening words.</p>
  <h3>What is rheumatoid arthritis?</h3>
  <p>It’s a disease.</p>
  <h3>What causes it?</h3>
  <p>Nobody knows.</p>
  <p>   </p>
</div>
<h2>Start Here</h2>
<ul><li>A link list</li></ul>
</body></html>
"""


def test_niams_sections_follow_h2_and_h3() -> None:
    page = extract_page(NIAMS_PAGE, "niams")

    assert page.title == "Rheumatoid Arthritis"
    assert [section.heading for section in page.sections] == [
        "Rheumatoid Arthritis",
        "Overview of Rheumatoid Arthritis",
        "What happens?",
    ]
    assert page.sections[0].paragraphs == ("Intro.",)
    assert page.sections[2].paragraphs == ("- B",)


def test_niams_stops_at_related_links() -> None:
    page = extract_page(NIAMS_PAGE, "niams")

    every_word = " ".join(
        [section.heading for section in page.sections]
        + [paragraph for section in page.sections for paragraph in section.paragraphs]
    )
    assert "research" not in every_word.lower()
    assert "Should not be read" not in every_word
    assert "Menu item" not in every_word


def test_niams_skips_tabs_and_menus_inside_the_main_text() -> None:
    html = """
    <main>
      <h1>Rheumatoid Arthritis</h1>
      <ul class="nav navigation-tabs" role="tablist">
        <li><a href="#tabbed-navigation">Overview, Symptoms, &amp; Causes</a></li>
        <li><a href="/diagnosis">Diagnosis, Treatment, and Steps to Take</a></li>
      </ul>
      <nav><ul><li>Breadcrumb</li></ul></nav>
      <h2>Overview</h2>
      <p>Real text.</p>
    </main>
    """

    page = extract_page(html, "niams")

    assert page.sections == (Section("Overview", ("Real text.",)),)


def test_a_list_inside_a_list_item_is_read_once() -> None:
    html = """
    <main><h1>T</h1><h2>Lifestyle</h2>
      <ul><li>Rest and exercise.<ul><li>Rest helps.</li><li>Exercise helps.</li></ul></li></ul>
    </main>
    """

    page = extract_page(html, "niams")

    assert page.sections[0].paragraphs == (
        "- Rest and exercise.",
        "- Rest helps.",
        "- Exercise helps.",
    )


def test_medlineplus_takes_only_the_summary() -> None:
    page = extract_page(MEDLINEPLUS_PAGE, "medlineplus")

    assert page.title == "Rheumatoid Arthritis"
    assert page.sections == (
        Section("Rheumatoid Arthritis", ("Opening words.",)),
        Section("What is rheumatoid arthritis?", ("It's a disease.",)),
        Section("What causes it?", ("Nobody knows.",)),
    )


def test_curly_quotes_become_straight_quotes() -> None:
    page = extract_page("<main><h1>“Joint” care</h1><h2>Don’t wait</h2><p>Ok.</p></main>", "niams")

    assert page.title == '"Joint" care'
    assert page.sections[0].heading == "Don't wait"


def test_empty_sections_are_dropped() -> None:
    page = extract_page("<main><h1>T</h1><h2>Empty</h2><h2>Full</h2><p>Words.</p></main>", "niams")

    assert [section.heading for section in page.sections] == ["Full"]


@pytest.mark.parametrize("site", ["niams", "medlineplus"])
def test_page_without_main_content_is_refused(site: str) -> None:
    with pytest.raises(ExtractionError, match="no main content found"):
        extract_page("<html><body><p>Nothing here.</p></body></html>", site)  # type: ignore[arg-type]


def test_word_count_counts_every_section() -> None:
    page = ExtractedPage(
        title="Title words here",
        sections=(
            Section("One", ("two words", "and three more")),
            Section("Two", ("four words in here",)),
        ),
    )

    assert page.word_count == 9
