"""PubMed's official search API (NCBI E-utilities): new research for the daily job.

PubMed's own pages refuse programs, but its API is made for them. Each search
asks for the 3 most relevant papers added in the last 2 days; then one fetch
gets their abstracts, which Claude reads in place of a page. The API asks for
at most 3 requests a second, a tool name and (optionally) a contact email, so
requests wait 0.4 seconds between them and say they're from Embr.

Searches pick the 3 most relevant over 2 days rather than 7: over 7 days the
same top papers would come back all week and be skipped as already seen.
"""

import asyncio
import datetime as dt
import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from urllib.parse import urlencode
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

from embr_api.chat.providers import Usage
from embr_api.models.about_you import TOPICS as TOPIC_ORDER
from embr_api.news.fetch import JSON_TYPES, XML_TYPES, DownloadRefusedError, Fetch
from embr_api.news.search import Found, SearchResult
from embr_api.schemas.about_you import Topic

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
PAPER_PREFIX = "https://pubmed.ncbi.nlm.nih.gov/"
PAPER_URL = PAPER_PREFIX + "{pmid}/"
TOOL = "embr"
PAUSE_SECONDS = 0.4
PER_QUERY = 3
DAYS = 2
# Added to every search: English only, and no studies in lab animals
FILTER = " AND english[la] NOT (mice[tiab] OR rats[tiab] OR murine[tiab])"

Pause = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class PubMedQuery:
    # PubMed's search language: [tiab] means the title or abstract
    term: str
    # The "about you" topics the papers it finds are for
    topics: tuple[Topic, ...]


# Ryan checks this list; change it here and nowhere else
_PAIN = '(arthritis[tiab] OR "chronic pain"[tiab])'
PUBMED_QUERIES: tuple[PubMedQuery, ...] = (
    PubMedQuery(
        '"rheumatoid arthritis"[tiab] AND (patients[tiab] OR trial[tiab])', ("research_news",)
    ),
    PubMedQuery("osteoarthritis[tiab] AND (patients[tiab] OR trial[tiab])", ("research_news",)),
    PubMedQuery(
        f'{_PAIN} AND (exercise[tiab] OR "physical activity"[tiab])', ("exercise_movement",)
    ),
    PubMedQuery(f"{_PAIN} AND (sleep[tiab] OR fatigue[tiab])", ("sleep_energy",)),
    PubMedQuery(f"{_PAIN} AND (work[tiab] OR employment[tiab] OR travel[tiab])", ("work_travel",)),
    PubMedQuery(
        f"{_PAIN} AND (depression[tiab] OR anxiety[tiab] OR coping[tiab])", ("mood_coping",)
    ),
    PubMedQuery(
        "arthritis[tiab] AND (assistive[tiab] OR device[tiab] OR splint[tiab] OR orthosis[tiab])",
        ("gadgets_tools",),
    ),
)


class PubMedError(Exception):
    """PubMed answered with something that couldn't be read."""


class PubMedFinder:
    """Lists new papers, with their abstracts, for every search in `queries`."""

    name = "PubMed"

    def __init__(
        self,
        fetch: Fetch,
        *,
        email: str = "",
        pause: Pause = asyncio.sleep,
        queries: Sequence[PubMedQuery] = PUBMED_QUERIES,
        per_query: int = PER_QUERY,
    ) -> None:
        self.fetch = fetch
        self.email = email
        self.pause = pause
        self.queries = queries
        self.per_query = per_query

    async def find(self, today: dt.date) -> SearchResult:
        topics: dict[str, set[Topic]] = {}
        errors: list[str] = []
        for number, query in enumerate(self.queries):
            if number:
                await self.pause(PAUSE_SECONDS)
            try:
                pmids = await self._search(query.term)
            except (DownloadRefusedError, PubMedError) as error:
                errors.append(f"a search failed: {error}")
                continue
            for pmid in pmids:
                topics.setdefault(pmid, set()).update(query.topics)

        found: list[Found] = []
        if topics:
            await self.pause(PAUSE_SECONDS)
            try:
                papers = await fetch_abstracts(self.fetch, list(topics), email=self.email)
            except (DownloadRefusedError, PubMedError) as error:
                errors.append(str(error))
                papers = []
            for paper in papers:
                tags = sorted(topics[_pmid(paper.url)], key=TOPIC_ORDER.index)
                found.append(replace(paper, topics=tuple(tags)))
        return SearchResult(found, 0, Usage(0, 0), "; ".join(dict.fromkeys(errors)) or None)

    async def _search(self, term: str) -> list[str]:
        params: dict[str, str | int] = {
            "db": "pubmed",
            "term": term + FILTER,
            "reldate": DAYS,
            "datetype": "edat",
            "retmax": self.per_query,
            "sort": "relevance",
            "retmode": "json",
        }
        body = await self.fetch(f"{ESEARCH}?{_query(params, self.email)}", kinds=JSON_TYPES)
        try:
            pmids = json.loads(body)["esearchresult"]["idlist"]
        except (ValueError, KeyError, TypeError) as error:
            raise PubMedError("PubMed's reply couldn't be read") from error
        # Only plain numbers go into the next request's address
        return [pmid for pmid in pmids if isinstance(pmid, str) and pmid.isdigit()]


async def fetch_abstracts(fetch: Fetch, pmids: Sequence[str], *, email: str = "") -> list[Found]:
    """The papers' titles and abstracts, as items to read; papers without an abstract
    are left out. Raises DownloadRefusedError or PubMedError when it fails."""
    params = {"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"}
    body = await fetch(f"{EFETCH}?{_query(params, email)}", kinds=XML_TYPES)
    try:
        root = fromstring(body)
    except (ParseError, DefusedXmlException) as error:
        raise PubMedError("PubMed's reply couldn't be read") from error
    papers = (_paper(article) for article in root.iter("PubmedArticle"))
    return [paper for paper in papers if paper is not None]


def _paper(article: Element) -> Found | None:
    pmid = (article.findtext("MedlineCitation/PMID") or "").strip()
    title = _text(article.find("MedlineCitation/Article/ArticleTitle"))
    sections = [
        f"{section.get('Label')}: {_text(section)}" if section.get("Label") else _text(section)
        for section in article.iterfind("MedlineCitation/Article/Abstract/AbstractText")
        if _text(section)
    ]
    if not pmid.isdigit() or not sections:
        return None
    text = f"{title}\n\n" + "\n".join(sections)
    published_on = _day(article.find("MedlineCitation/Article/ArticleDate"))
    return Found(
        PAPER_URL.format(pmid=pmid),
        title,
        None,
        text=text,
        published_on=published_on,
        new_by_source=True,
    )


def _text(element: Element | None) -> str:
    """An element's words, inline tags (italics, superscripts) included."""
    return " ".join("".join(element.itertext()).split()) if element is not None else ""


def _day(element: Element | None) -> dt.date | None:
    if element is None:
        return None
    try:
        return dt.date(
            int(element.findtext("Year") or ""),
            int(element.findtext("Month") or ""),
            int(element.findtext("Day") or ""),
        )
    except ValueError:
        return None


def _pmid(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1]


def _query(params: Mapping[str, str | int], email: str) -> str:
    return urlencode({**params, "tool": TOOL, **({"email": email} if email else {})})
