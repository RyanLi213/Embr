"""PubMed's search API: new papers' abstracts become items to read, without opening
PubMed's pages (which refuse programs). Replies are strings here, so nothing touches
the internet."""

import asyncio
import datetime as dt
import json
from urllib.parse import parse_qs, urlsplit

from embr_api.news.fetch import HTML_TYPES, JSON_TYPES, XML_TYPES, DownloadRefusedError
from embr_api.news.pubmed import (
    PUBMED_QUERIES,
    PubMedFinder,
    PubMedQuery,
    fetch_abstracts,
)
from embr_api.news.search import Found, SearchResult
from embr_api.news.sources import site_name

TODAY = dt.date(2026, 12, 18)
WALKING = PubMedQuery("osteoarthritis[tiab] AND walking[tiab]", ("exercise_movement",))
SLEEP = PubMedQuery("arthritis[tiab] AND sleep[tiab]", ("sleep_energy",))


def _ids(*pmids: str) -> str:
    return json.dumps({"esearchresult": {"idlist": list(pmids)}})


def _paper(pmid: str, title: str, *sections: tuple[str | None, str], day: bool = True) -> str:
    texts = "".join(
        f'<AbstractText Label="{label}">{text}</AbstractText>'
        if label
        else f"<AbstractText>{text}</AbstractText>"
        for label, text in sections
    )
    abstract = f"<Abstract>{texts}</Abstract>" if sections else ""
    date = (
        '<ArticleDate DateType="Electronic"><Year>2026</Year><Month>12</Month>'
        "<Day>17</Day></ArticleDate>"
        if day
        else ""
    )
    return (
        f"<PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article>"
        f"<ArticleTitle>{title}</ArticleTitle>{abstract}{date}"
        "</Article></MedlineCitation></PubmedArticle>"
    )


def _set(*papers: str) -> str:
    return f'<?xml version="1.0"?><PubmedArticleSet>{"".join(papers)}</PubmedArticleSet>'


WALKING_PAPER = _paper(
    "111",
    "Walking for <i>knee</i> osteoarthritis",
    ("BACKGROUND", "Knee pain limits walking."),
    ("RESULTS", "Walking three times a week eased pain."),
)
SLEEP_PAPER = _paper("222", "Sleep and arthritis pain", (None, "Poor sleep made pain worse."))


class Pretend:
    """Plays PubMed: searches give `ids` by query term, a fetch gives `papers`."""

    def __init__(self, ids: dict[str, str | Exception], papers: str | Exception = "") -> None:
        self.ids = ids
        self.papers = papers
        self.asked: list[tuple[str, dict[str, list[str]], frozenset[str]]] = []
        self.pauses: list[float] = []

    async def fetch(self, url: str, *, kinds: frozenset[str] = HTML_TYPES) -> str:
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        self.asked.append((parts.path.rsplit("/", 1)[-1], query, kinds))
        if parts.path.endswith("esearch.fcgi"):
            term = query["term"][0]
            reply = next(value for key, value in self.ids.items() if term.startswith(key))
        else:
            reply = self.papers
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def pause(self, seconds: float) -> None:
        self.pauses.append(seconds)


def _find(
    pretend: Pretend, queries: tuple[PubMedQuery, ...] = (WALKING, SLEEP), email: str = ""
) -> SearchResult:
    finder = PubMedFinder(pretend.fetch, email=email, pause=pretend.pause, queries=queries)
    return asyncio.run(finder.find(TODAY))


def test_each_search_asks_for_the_3_most_relevant_papers_of_the_last_2_days() -> None:
    pretend = Pretend({WALKING.term: _ids()})

    _find(pretend, (WALKING,))

    name, query, kinds = pretend.asked[0]
    assert name == "esearch.fcgi"
    assert kinds == JSON_TYPES
    assert query == {
        "db": ["pubmed"],
        "term": [WALKING.term + " AND english[la] NOT (mice[tiab] OR rats[tiab] OR murine[tiab])"],
        "reldate": ["2"],
        "datetype": ["edat"],
        "retmax": ["3"],
        "sort": ["relevance"],
        "retmode": ["json"],
        "tool": ["embr"],
    }


def test_the_contact_email_is_sent_when_it_is_set() -> None:
    pretend = Pretend({WALKING.term: _ids("111")}, _set(WALKING_PAPER))

    _find(pretend, (WALKING,), email="someone@example.org")

    assert all(query["email"] == ["someone@example.org"] for _, query, _ in pretend.asked)


def test_one_fetch_gets_every_paper_s_abstract() -> None:
    pretend = Pretend({WALKING.term: _ids("111"), SLEEP.term: _ids("222")}, _set(WALKING_PAPER))

    _find(pretend)

    fetches = [(query, kinds) for name, query, kinds in pretend.asked if name == "efetch.fcgi"]
    assert len(fetches) == 1
    query, kinds = fetches[0]
    assert (query["db"], query["id"], query["retmode"]) == (["pubmed"], ["111,222"], ["xml"])
    assert kinds == XML_TYPES


def test_a_paper_becomes_an_address_with_its_abstract_day_and_topics() -> None:
    pretend = Pretend({WALKING.term: _ids("111")}, _set(WALKING_PAPER))

    result = _find(pretend, (WALKING,))

    assert result.found == [
        Found(
            "https://pubmed.ncbi.nlm.nih.gov/111/",
            "Walking for knee osteoarthritis",
            None,
            text=(
                "Walking for knee osteoarthritis\n\nBACKGROUND: Knee pain limits walking.\n"
                "RESULTS: Walking three times a week eased pain."
            ),
            published_on=dt.date(2026, 12, 17),
            topics=("exercise_movement",),
            new_by_source=True,
        )
    ]
    assert (result.searches, result.error) == (0, None)


def test_a_paper_without_a_day_still_counts() -> None:
    paper = _paper("111", "A study", (None, "It helped."), day=False)
    pretend = Pretend({WALKING.term: _ids("111")}, _set(paper))

    result = _find(pretend, (WALKING,))

    assert result.found[0].published_on is None


def test_a_paper_without_an_abstract_is_skipped() -> None:
    pretend = Pretend(
        {WALKING.term: _ids("111", "333")}, _set(WALKING_PAPER, _paper("333", "Title only"))
    )

    result = _find(pretend, (WALKING,))

    assert [found.url for found in result.found] == ["https://pubmed.ncbi.nlm.nih.gov/111/"]


def test_a_paper_two_searches_find_is_one_address_with_both_topics() -> None:
    pretend = Pretend({WALKING.term: _ids("111"), SLEEP.term: _ids("111")}, _set(WALKING_PAPER))

    result = _find(pretend)

    assert [found.topics for found in result.found] == [("exercise_movement", "sleep_energy")]
    fetched = [query["id"] for name, query, _ in pretend.asked if name == "efetch.fcgi"]
    assert fetched == [["111"]]


def test_it_waits_between_requests() -> None:
    pretend = Pretend({WALKING.term: _ids("111"), SLEEP.term: _ids("222")}, _set(WALKING_PAPER))

    _find(pretend)

    # 3 requests: a pause before the 2nd search and before the fetch
    assert pretend.pauses == [0.4, 0.4]


def test_a_failed_search_is_noted_and_the_other_still_counts() -> None:
    pretend = Pretend(
        {WALKING.term: DownloadRefusedError("the site answered 429"), SLEEP.term: _ids("222")},
        _set(SLEEP_PAPER),
    )

    result = _find(pretend)

    assert [found.url for found in result.found] == ["https://pubmed.ncbi.nlm.nih.gov/222/"]
    assert result.error == "a search failed: the site answered 429"


def test_a_broken_search_reply_is_noted() -> None:
    pretend = Pretend({WALKING.term: "not json"})

    result = _find(pretend, (WALKING,))

    assert (result.found, result.error) == ([], "a search failed: PubMed's reply couldn't be read")


def test_a_broken_fetch_reply_gives_an_error() -> None:
    pretend = Pretend({WALKING.term: _ids("111")}, "<PubmedArticleSet><PubmedArticle>")

    result = _find(pretend, (WALKING,))

    assert (result.found, result.error) == ([], "PubMed's reply couldn't be read")


def test_no_papers_means_nothing_is_fetched() -> None:
    pretend = Pretend({WALKING.term: _ids(), SLEEP.term: _ids()})

    result = _find(pretend)

    assert [name for name, _, _ in pretend.asked] == ["esearch.fcgi", "esearch.fcgi"]
    assert (result.found, result.error) == ([], None)


def test_ids_that_are_not_numbers_are_ignored() -> None:
    pretend = Pretend({WALKING.term: _ids("111", "1&db=x")}, _set(WALKING_PAPER))

    _find(pretend, (WALKING,))

    fetched = [query["id"] for name, query, _ in pretend.asked if name == "efetch.fcgi"]
    assert fetched == [["111"]]


def test_fetch_abstracts_gives_papers_by_id_for_the_benchmark() -> None:
    pretend = Pretend({}, _set(SLEEP_PAPER))

    papers = asyncio.run(fetch_abstracts(pretend.fetch, ["222"]))

    assert [(paper.url, paper.text) for paper in papers] == [
        (
            "https://pubmed.ncbi.nlm.nih.gov/222/",
            "Sleep and arthritis pain\n\nPoor sleep made pain worse.",
        )
    ]


def test_there_are_7_searches_covering_every_topic() -> None:
    topics = {topic for query in PUBMED_QUERIES for topic in query.topics}

    assert len(PUBMED_QUERIES) == 7
    assert topics == {
        "research_news",
        "exercise_movement",
        "sleep_energy",
        "work_travel",
        "mood_coping",
        "gadgets_tools",
    }


def test_pubmed_items_say_they_are_from_pubmed() -> None:
    assert site_name("https://pubmed.ncbi.nlm.nih.gov/111/") == "PubMed"
