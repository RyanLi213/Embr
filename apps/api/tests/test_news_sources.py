"""The daily job's fixed searches and the only sites it may read news from."""

import re
from typing import get_args

from embr_api.news.sources import ALLOWED_SITES, TOPICS, site_name
from embr_api.schemas.about_you import Topic

# A bare domain, maybe with a path after it: no "https://", no "*", no trailing slash
BARE_SITE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+(/[a-z0-9_/-]+)?$")


def test_there_are_8_to_12_searches() -> None:
    assert 8 <= len(TOPICS) <= 12


def test_each_search_is_for_at_least_one_about_you_topic() -> None:
    for search in TOPICS:
        assert search.topics, search.query
        assert set(search.topics) <= set(get_args(Topic)), search.query


def test_searches_are_not_repeated() -> None:
    queries = [search.query for search in TOPICS]
    assert len(queries) == len(set(queries))


def test_every_site_is_a_bare_domain_with_an_optional_path() -> None:
    for site in ALLOWED_SITES:
        assert BARE_SITE.match(site), site


def test_sites_are_not_repeated() -> None:
    assert len(ALLOWED_SITES) == len(set(ALLOWED_SITES))


def test_searches_only_use_sites_that_let_programs_download_pages() -> None:
    # PubMed, PMC, Medical Xpress, arthritis.org and arthritis.ca refused the first real
    # run's downloads; research now comes from PubMed's API and news from feeds
    assert ALLOWED_SITES == (
        "niams.nih.gov",
        "versusarthritis.org",
        "arthritis-uk.org",
        "creakyjoints.org",
        "rheumatology.org",
        "eular.org",
        "fda.gov",
    )


def test_arthritis_uk_gets_its_name() -> None:
    assert site_name("https://www.arthritis-uk.org/information-and-support/") == "Arthritis UK"


def test_every_allowed_site_has_a_name() -> None:
    for site in ALLOWED_SITES:
        domain = site.split("/")[0]
        assert site_name(f"https://{site}/page") != domain, site


def test_a_known_site_gets_its_name() -> None:
    assert site_name("https://www.arthritis.org/news/new-opener") == "Arthritis Foundation"


def test_a_subdomain_gets_its_own_name_when_it_has_one() -> None:
    assert site_name("https://www.niams.nih.gov/news") == "NIAMS"
    assert site_name("https://www.nichd.nih.gov/news") == "NIH"


def test_an_unknown_site_is_shown_as_its_domain() -> None:
    assert site_name("https://www.example.com/a/b") == "example.com"
