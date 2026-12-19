# Ask Embr step 2 fix: news sources that let programs in — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the daily job find news it can actually read: PubMed's official search API for research, RSS feeds for news, and Claude web search only on sites that allow downloads.

**Architecture:** A new `Finder` interface sits next to the web `Searcher`. Two finders: `FeedFinder` (RSS, gives links and dates; pages are downloaded as now) and `PubMedFinder` (E-utilities, gives the abstract itself, so PubMed's blocked pages are never downloaded). `collect` runs the finders first, then the web searches, and merges everything by address as now. Same branch as step 2 (`feature/ask-embr-whats-new`), same pull request.

**Tech Stack:** httpx (the existing guarded `download`), `defusedxml` for feeds and PubMed's XML, pytest.

**Spec:** `docs/ai-informant-design.md` ("Daily what's new"), step 2's plan `docs/plans/2026-12-18-ask-embr-whats-new.md`. Why: the first real run (2026-12-18) kept 2 of 133 new links; 87 were refused (403/429) by PubMed, PMC, Medical Xpress, arthritis.org and arthritis.ca, and 27 PMC pages were bot checks.

## What was checked (2026-12-18)

- ScienceDaily's arthritis feed (`https://www.sciencedaily.com/rss/health_medicine/arthritis.xml`): 60 items with dates; its article pages download (200, HTML).
- CreakyJoints' feed (`https://creakyjoints.org/feed/`): 10 items, about one a week; pages download.
- PubMed E-utilities: `esearch` with `reldate=7&datetype=edat` filters to the last 7 days exactly; `efetch&retmode=xml` gives `ArticleTitle`, `AbstractText` (sometimes several, with `Label`) and `ArticleDate`. Arthritis or chronic pain: about 350 new papers a week, many lab studies.
- Medical Xpress: its search feed is loose (first item was about multiple sclerosis), teasers are 26 words, and its pages refuse downloads. **Dropped.**

## Ryan's choices (2026-12-18)

1. The job names itself: `NEWS_USER_AGENT = "EmbrNewsBot/1.0 (+https://embr-lovat.vercel.app)"` for every download, and `tool=embr` for PubMed.
2. PubMed gets a contact email from the setting `EMBR_NCBI_EMAIL` (`ncbi_email: str = ""`; blank means it isn't sent). Ryan puts it in `apps/api/.env` and `infra/terraform.tfvars` (Terraform variable `ncbi_email`, default `""`, passed to the job); it never goes in a committed file.
3. Medical Xpress dropped (above).

## Global Constraints

- Never get around a site's block (no browser disguise, no retry loops on 403/429).
- PubMed: at most 3 requests a second (pause 0.4 s between requests), at most 3 papers per query, English only.
- Feeds and PubMed cost nothing; only Claude's reading is counted against the $0.50 run limit.
- Full text is still never stored; an abstract is read and only the form is saved.
- The reader still has no tools; abstracts and feed pages go through the same `<page>` tags and checks.
- No test calls Claude or the internet.

## Review Focus

1. A feed or PubMed is down or returns broken XML: noted, the other sources still run, the run finishes.
2. A PubMed paper with no abstract: skipped, never read with only a title.
3. The same paper found by two PubMed queries, or by PubMed and a web search: read once, topics merged.
4. A feed item older than 7 days: not read.
5. An XML bomb or huge reply: `defusedxml` refuses it and the 2 MB cap still applies.

---

### Task 1: Download feeds and API replies

**Files:** Modify `apps/api/src/embr_api/news/fetch.py`; Test `apps/api/tests/test_news_fetch.py`

**Interfaces:**
- Produces: `download(client, url, resolve=system_resolve, *, kinds: frozenset[str] = HTML_TYPES) -> str`; `XML_TYPES = frozenset({"application/rss+xml", "application/atom+xml", "application/xml", "text/xml"})`; `JSON_TYPES = frozenset({"application/json"})` (check `esearch`'s real type when building; add it if different).

- [ ] Tests first: an RSS reply is refused by default ("not HTML") and accepted with `kinds=XML_TYPES`; a JSON reply accepted with `kinds=JSON_TYPES`; every other guard (redirect re-check, size, timeout) unchanged.
- [ ] Add `kinds`; the error message says what was expected. Rename the docstring's "HTML only" accordingly.
- [ ] `uv run pytest tests/test_news_fetch.py` passes.

### Task 2: Finders in the job

**Files:** Modify `news/search.py`, `news/collect.py`, `chat/fakes.py`; Test `tests/test_news_collect.py`

**Interfaces:**
- Produces: `Found` gains `text: str | None = None` (already-fetched text, e.g. an abstract), `published_on: dt.date | None = None`, `topics: tuple[Topic, ...] = ()`. `class Finder(Protocol): async def find(self, today: dt.date) -> SearchResult`. `collect(..., *, finders: Sequence[Finder] = (), topics=TOPICS, cost_limit=0.50)`. `FakeFinder(found=(), error=None)` in `chat/fakes.py`.

- [ ] Tests first:
  - a finder's item with `text` is read without calling `download`;
  - a finder's item without `text` is downloaded as now;
  - its `topics` reach the saved item, merged with a web search that found the same address;
  - a finder's `published_on` replaces the date Claude wrote (the age rule uses it);
  - a finder with an error is noted as `"{name}: {error}"` and the web searches still run;
  - finder items add no search fee.
- [ ] Implement: finders run first, then the web searches; `searches` counts only web searches; `_read_and_save` uses `found.text` when set (the page hash is of that text).
- [ ] `uv run pytest tests/test_news_collect.py` passes.

### Task 3: RSS feeds

**Files:** Create `news/feeds.py`; Test `tests/test_news_feeds.py`; `uv add defusedxml` and `uv add --dev types-defusedxml`

**Interfaces:**
- Produces: `Feed(name: str, url: str, topics: tuple[Topic, ...])`; `FEEDS = (Feed("ScienceDaily", ".../rss/health_medicine/arthritis.xml", ("research_news",)), Feed("CreakyJoints", "https://creakyjoints.org/feed/", ()))`; `MAX_FEED_AGE_DAYS = 7`; `FeedFinder(fetch: Download, feeds=FEEDS)` with `fetch` taking `kinds`.

- [ ] Tests first (feeds as strings in the test): items from the last 7 days become `Found(url=link, title, published_on, topics)`, older ones are left out; the channel's own link is never an item; an item without a link or date is skipped; one feed failing or with broken XML gives `error` and the other feed still counts; an entity-expansion feed is refused.
- [ ] Implement with `defusedxml.ElementTree.fromstring`; dates with `email.utils.parsedate_to_datetime`.
- [ ] `uv run pytest tests/test_news_feeds.py` passes.

### Task 4: PubMed's search API

**Files:** Create `news/pubmed.py`; Modify `news/sources.py` (`SITE_NAMES` gets `"pubmed.ncbi.nlm.nih.gov": "PubMed"`); Test `tests/test_news_pubmed.py`

**Interfaces:**
- Produces: `PubMedQuery(term: str, topics: tuple[Topic, ...])`; `PUBMED_QUERIES` (below; Ryan checks); `PubMedFinder(fetch, pause=asyncio.sleep, queries=PUBMED_QUERIES, per_query=3)`; `fetch_abstracts(fetch, pmids, pause=asyncio.sleep) -> list[Found]` (the benchmark reuses it).

`PUBMED_QUERIES`, each with `AND english[la] NOT (mice[tiab] OR rats[tiab] OR murine[tiab])` added, so lab-animal studies are left out:

| Term | Topics |
|---|---|
| `"rheumatoid arthritis"[tiab] AND (patients[tiab] OR trial[tiab])` | research_news |
| `osteoarthritis[tiab] AND (patients[tiab] OR trial[tiab])` | research_news |
| `(arthritis[tiab] OR "chronic pain"[tiab]) AND (exercise[tiab] OR "physical activity"[tiab])` | exercise_movement |
| `(arthritis[tiab] OR "chronic pain"[tiab]) AND (sleep[tiab] OR fatigue[tiab])` | sleep_energy |
| `(arthritis[tiab] OR "chronic pain"[tiab]) AND (work[tiab] OR employment[tiab] OR travel[tiab])` | work_travel |
| `(arthritis[tiab] OR "chronic pain"[tiab]) AND (depression[tiab] OR anxiety[tiab] OR coping[tiab])` | mood_coping |
| `arthritis[tiab] AND (assistive[tiab] OR device[tiab] OR splint[tiab] OR orthosis[tiab])` | gadgets_tools |

- [ ] Tests first (replies as strings): `esearch` is called with `db=pubmed`, the term, `reldate=7`, `datetype=edat`, `retmax=3`, `sort=relevance`, `retmode=json`; one `efetch` for all ids; title plus every `AbstractText` (with its `Label`) becomes `text`; a paper without an abstract is skipped; the same id from two queries is one `Found` with both topics; `url` is `https://pubmed.ncbi.nlm.nih.gov/{pmid}/`; `published_on` from `ArticleDate`; a pause of 0.4 s between requests; a failed request gives `error` and keeps what was found.
- [ ] Implement.
- [ ] `uv run pytest tests/test_news_pubmed.py` passes.

### Task 5: Sites, reader rule, wiring

**Files:** Modify `news/sources.py`, `news/read.py`, `news/collect.py`; Test `tests/test_news_sources.py`, `tests/test_news_read.py`, `tests/test_news_collect.py`

- [ ] Tests first: `ALLOWED_SITES` is `niams.nih.gov, versusarthritis.org, arthritis-uk.org, creakyjoints.org, rheumatology.org, eular.org, fda.gov` (arthritis.org, arthritis.ca, Medical Xpress, ScienceDaily's path and the rest of nih.gov out); `site_name` knows Arthritis UK; `READ_SYSTEM` says a page listing many articles (an index or list of headlines) is never kept; `run_job` passes both finders in real mode and none in fake mode.
- [ ] Implement; the User-Agent follows Ryan's choice 1.
- [ ] `uv run pytest tests/test_news_*.py` passes.

### Task 6: Benchmark reads PubMed by id

**Files:** Modify `bench/news_reading.py`; Test `tests/test_bench_news.py`

- [ ] Test first: a labelled PubMed address is re-read from `fetch_abstracts` (cached like pages), never by downloading the page.
- [ ] Implement; `uv run pytest tests/test_bench_news.py` passes.

### Task 7: Docs, checks

- [ ] `docs/ai-informant-design.md` ("Daily what's new": the three kinds of source), `docs/deploy.md` (sources, cost about $0.20 a run), `docs/benchmark.md` (where items come from), `docs/testing.md` (counts and new files).
- [ ] Step 3's plan: drop "has run for a few days" (it starts once step 2 is merged and one live run passed); add "decide at step 3 whether the agent gets the PubMed and feed finders as tools".
- [ ] All checks: ruff, mypy, API tests with coverage, `pnpm lint`, `pnpm typecheck`. Web is unchanged, so no e2e run needed unless a web file changes.

### Task 8 (Ryan)

- [ ] One local run (`uv run python -m embr_api.news.collect` in `apps/api`). If it gives 40 or more new items, label them; if not, run again the next day.
