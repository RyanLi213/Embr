"""What the daily job searches for, and the only sites it may read news from.

Each search is tied to the "about you" topics it serves, so what's found can be
matched to the people who picked those topics. Ryan checks every line of both
lists; change them here and nowhere else.
"""

from dataclasses import dataclass
from urllib.parse import urlsplit

from embr_api.schemas.about_you import Topic


@dataclass(frozen=True)
class SearchTopic:
    # What's typed into the web search
    query: str
    # The "about you" topics what it finds is for
    topics: tuple[Topic, ...]


TOPICS: tuple[SearchTopic, ...] = (
    SearchTopic("new assistive devices and gadgets for arthritic hands", ("gadgets_tools",)),
    SearchTopic("kitchen and household tools for people with arthritis", ("gadgets_tools",)),
    SearchTopic("rheumatoid arthritis research news", ("research_news",)),
    SearchTopic("osteoarthritis research news", ("research_news",)),
    SearchTopic(
        "newly approved arthritis treatments and devices", ("research_news", "gadgets_tools")
    ),
    SearchTopic(
        "exercise and physical activity for people with arthritis or chronic pain",
        ("exercise_movement",),
    ),
    SearchTopic("sleep and fatigue for people with arthritis or chronic pain", ("sleep_energy",)),
    SearchTopic("working and travelling with arthritis or chronic pain", ("work_travel",)),
    SearchTopic(
        "mood, coping and mental health for people with arthritis or chronic pain",
        ("mood_coping",),
    ),
    SearchTopic("knee and hip osteoarthritis self-management", ("exercise_movement",)),
)

# Searches only return pages from these. A domain covers its subdomains too; a
# path limits it to that part of the site. Only sites that let programs download
# their pages: PubMed, PMC, Medical Xpress, arthritis.org and arthritis.ca refused
# the first real run (2026-12-18), so research comes from PubMed's API
# (news/pubmed.py) and news from feeds (news/feeds.py) instead
ALLOWED_SITES: tuple[str, ...] = (
    "niams.nih.gov",
    "versusarthritis.org",
    # Versus Arthritis's pages now redirect here
    "arthritis-uk.org",
    "creakyjoints.org",
    "rheumatology.org",
    "eular.org",
    "fda.gov",
)

# The name shown under each item, by domain. The longest match wins, so a
# subdomain with its own name (NIAMS) beats its parent (NIH)
SITE_NAMES: dict[str, str] = {
    "niams.nih.gov": "NIAMS",
    "pubmed.ncbi.nlm.nih.gov": "PubMed",
    "nih.gov": "NIH",
    "arthritis.org": "Arthritis Foundation",
    "arthritis.ca": "Arthritis Society Canada",
    "versusarthritis.org": "Versus Arthritis",
    "arthritis-uk.org": "Arthritis UK",
    "creakyjoints.org": "CreakyJoints",
    "rheumatology.org": "American College of Rheumatology",
    "eular.org": "EULAR",
    "fda.gov": "FDA",
    "sciencedaily.com": "ScienceDaily",
    "medicalxpress.com": "Medical Xpress",
}


def site_name(url: str) -> str:
    """Who published a page, e.g. "Arthritis Foundation"; an unknown site is its bare domain."""
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    matches = [domain for domain in SITE_NAMES if host == domain or host.endswith("." + domain)]
    if not matches:
        return host
    return SITE_NAMES[max(matches, key=len)]
