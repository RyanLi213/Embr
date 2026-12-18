# Ask Embr, pull request 1: the library and search — build plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Load trusted arthritis pages (NIAMS, MedlinePlus) into Postgres as searchable chunks with Voyage embeddings, and measure how often search finds the right page, for free on every pull request.

**Architecture:** A hand-run loader fetches a fixed list of pages, extracts their main text by heading, splits it into chunks, embeds them with Voyage (`voyage-4`, 1,024 numbers each) and saves them in two new tables (`library_documents`, `library_chunks`, pgvector with an HNSW index). A repository function finds the closest chunks to a query embedding. A benchmark scores search against human-checked questions using saved embeddings, so CI needs no keys and makes no paid calls. No route and no screen change in this pull request.

**Tech Stack:** Python 3.13, FastAPI app package `embr_api`, SQLAlchemy 2 async + asyncpg, Alembic, pgvector (`pgvector` Python package), `voyageai`, `httpx`, `beautifulsoup4`, pytest + Testcontainers.

**Spec:** `docs/ai-informant-design.md` (sections "The library", "The benchmark"). Later pull requests (about you, the chat, benchmark v1) get their own plans after this one merges.

## Global Constraints

- Ryan's git rules: **no commits until Ryan has seen the changed files and says "make the commits".** Each task below ends with a checkpoint naming its commit section and a suggested message (lowercase, past tense, one line, no body, no AI attribution). Work happens on a branch, never on `main`.
- Embedding model `voyage-4`, `output_dimension=1024`; `input_type="document"` for chunks, `"query"` for questions; cosine distance.
- Only public-domain text: NIAMS page text, and MedlinePlus **topic summaries only** (`#topic-summary`). Never MedlinePlus's A.D.A.M. encyclopedia or drug pages.
- Source names, exactly: `"NIAMS"` and `"MedlinePlus, National Library of Medicine"`.
- Requests to outside sites use the User-Agent `Mozilla/5.0 (compatible; library-loader/0.1)`: no project, repo or personal names.
- CI makes no paid or networked calls: tests use fakes and saved fixtures.
- Keys live only in `apps/api/.env` / `.env.production` (gitignored) and later Secret Manager. Never in code, tests, logs or chat. Never open or print `.env.production`.
- Existing gates hold: Ruff (line length 100), strict mypy, pytest coverage ≥ 90% of `embr_api`.
- Follow `skills.md` (migration recipe) and the layering in `apps/api` (models, repositories; no business logic in repositories).

## Review Focus

1. **A source page changes its layout** and extraction returns little or nothing: the loader must refuse to replace the stored page (fewer than 100 words counts as a failure) and say which page. Test in Task 4.
2. **A network failure partway through a load** must not delete pages from the library: unlisted pages are removed only when every listed page loaded. Test in Task 4.
3. **Switching the embedding model** (say to `voyage-4-lite`) must never mix two kinds of numbers: search only reads chunks made with the current model, and the loader re-embeds a page whose content is unchanged but whose chunks came from another model. Tests in Task 4.
4. **Odd characters in pages** (NIAMS headings contain non-breaking spaces; curly quotes) must be normalized, so a heading reads "Overview of Rheumatoid Arthritis" and matches the benchmark labels. Test in Task 2.
5. **The Voyage key is missing:** the loader stops with a plain message before fetching anything or touching the database. Test in Task 4.

---

### Task 0: Branch and Ryan's Voyage setup

- [ ] **Step 1: Create the branch from an up-to-date `main`.** The uncommitted `TODO.md`, `DONE.md`, `docs/ai-informant-design.md` and this plan come along.

Run: `git switch main && git pull && git switch -c feature/ask-embr-library`
Expected: `Switched to a new branch 'feature/ask-embr-library'`, and `git status` still lists those files.

- [ ] **Step 2: Ryan sets up Voyage (he does this himself; no key goes in chat).**
  1. Make an account at Voyage AI and add a card.
  2. Training opt-out: Ryan stays opted in for now. Whether to opt out is decided before the chat goes live (tracked in `TODO.md`).
  3. Make an API key and add `EMBR_VOYAGE_API_KEY=<key>` to `apps/api/.env`.

Expected: Ryan says it's done. Tasks 1 to 4 don't need the key; Task 5 does.

---

### Task 1: The library tables

**Files:**
- Modify: `apps/api/pyproject.toml` (add `pgvector`), `apps/api/uv.lock`
- Create: `apps/api/src/embr_api/models/library.py`
- Modify: `apps/api/src/embr_api/models/__init__.py` (import the new models so Alembic sees them, as the others are)
- Create: `apps/api/migrations/versions/0004_create_library_tables.py`
- Test: `apps/api/tests/test_library_tables.py`

**Interfaces:**
- Produces: `EMBEDDING_DIMENSIONS = 1024`; models `LibraryDocument` and `LibraryChunk` (columns below); table and constraint names below.
- Not yet: the news-only columns in the design (AI summary, keep or drop, reason, published date) come with step 2's own migration.

`library_documents`: `id` uuid PK (`gen_random_uuid()`), `url` text unique not null, `kind` text not null with check `kind IN ('guide', 'news')`, `source` text not null, `title` text not null, `content_hash` text not null, `conditions` text[] not null default `'{}'`, `joints` text[] not null default `'{}'`, `topics` text[] not null default `'{}'`, `created_at` / `updated_at` timestamptz default `now()`. Constraint names follow migration 0003's style (`library_documents_pkey`, `library_documents_url_key`, `library_documents_kind_check`).

`library_chunks`: `id` uuid PK, `document_id` uuid not null FK → `library_documents.id` **on delete cascade**, `position` smallint not null, `heading` text not null, `text` text not null, `embedding` `vector(1024)` not null, `embedding_model` text not null, unique (`document_id`, `position`), and index `library_chunks_embedding_idx` using HNSW with `vector_cosine_ops`.

- [ ] **Step 1: Write the failing tests** in `tests/test_library_tables.py`, using `run_sql` from `conftest.py` and starting each test with `DELETE FROM library_documents`:
  - `test_chunks_are_deleted_with_their_document`: insert a document and two chunks, delete the document, `SELECT count(*) FROM library_chunks` is `0`.
  - `test_a_page_address_is_saved_once`: a second insert with the same `url` raises an integrity error naming `library_documents_url_key`.
  - `test_kind_must_be_guide_or_news`: `kind = 'blog'` raises, naming `library_documents_kind_check`.
  - `test_embeddings_must_have_1024_numbers`: inserting a 3-number vector raises (pgvector's dimension check).
  - `test_the_embedding_index_uses_cosine_distance`: `SELECT indexdef FROM pg_indexes WHERE indexname = 'library_chunks_embedding_idx'` contains `hnsw` and `vector_cosine_ops`.

- [ ] **Step 2: Run them and see them fail.**

Run (in `apps/api`; `--no-cov` because one file alone can't reach the 90% coverage gate): `uv run pytest tests/test_library_tables.py --no-cov`
Expected: FAIL, `relation "library_documents" does not exist`.

- [ ] **Step 3: Add `pgvector`** (`uv add pgvector` in `apps/api`), **write the models** with `pgvector.sqlalchemy.Vector(EMBEDDING_DIMENSIONS)` and `sqlalchemy.dialects.postgresql.ARRAY(Text)`, then **generate migration 0004** by the `skills.md` recipe and fix it by hand. Autogenerate misses the HNSW index options, so declare it explicitly: `postgresql_using="hnsw"`, `postgresql_ops={"embedding": "vector_cosine_ops"}`. The migration's docstring explains the two tables in plain words, like 0003's; `downgrade()` drops both tables.

- [ ] **Step 4: Run the tests and see them pass.**

Run: `uv run pytest tests/test_library_tables.py tests/test_database.py --no-cov`
Expected: PASS. (`test_database.py` applies every migration to a fresh Postgres.)

- [ ] **Step 5: Checkpoint.** Leave it uncommitted. Commit section: `added library tables`.

---

### Task 2: Reading the pages: extraction and chunks

**Files:**
- Modify: `apps/api/pyproject.toml` (add `beautifulsoup4`), `apps/api/uv.lock`
- Create: `apps/api/src/embr_api/library/__init__.py`
- Create: `apps/api/src/embr_api/library/pages.py`
- Create: `apps/api/src/embr_api/library/extract.py`
- Create: `apps/api/src/embr_api/library/chunking.py`
- Test: `apps/api/tests/test_library_extract.py`, `apps/api/tests/test_library_chunking.py`

**Interfaces:**
- Produces (`pages.py`): `Site = Literal["niams", "medlineplus"]`; `SOURCE_NAMES: dict[Site, str] = {"niams": "NIAMS", "medlineplus": "MedlinePlus, National Library of Medicine"}`; frozen dataclass `GuidePage(url: str, site: Site, conditions: tuple[str, ...])`; `GUIDE_PAGES: tuple[GuidePage, ...]`.
- Produces (`extract.py`): frozen dataclasses `Section(heading: str, paragraphs: tuple[str, ...])` and `ExtractedPage(title: str, sections: tuple[Section, ...])` with a `word_count` property; `class ExtractionError(Exception)`; `def extract_page(html: str, site: Site) -> ExtractedPage`.
- Produces (`chunking.py`): frozen dataclass `ChunkDraft(position: int, heading: str, text: str)`; `MAX_CHUNK_WORDS = 300`; `def chunk_page(page: ExtractedPage, max_words: int = MAX_CHUNK_WORDS) -> list[ChunkDraft]`; `def embedding_text(title: str, chunk: ChunkDraft) -> str` returning `f"{title}\n{chunk.heading}\n\n{chunk.text}"`.

**The page list** (`GUIDE_PAGES`; Ryan reviews it in Task 5). Conditions use the "about you" values `"ra"` and `"oa"`; empty means "for everyone":

| URL | site | conditions |
| --- | --- | --- |
| `https://www.niams.nih.gov/health-topics/arthritis` | niams | () |
| `https://www.niams.nih.gov/health-topics/rheumatoid-arthritis` | niams | ("ra",) |
| `https://www.niams.nih.gov/health-topics/rheumatoid-arthritis/diagnosis-treatment-and-steps-to-take` | niams | ("ra",) |
| `https://www.niams.nih.gov/health-topics/osteoarthritis` | niams | ("oa",) |
| `https://www.niams.nih.gov/health-topics/osteoarthritis/diagnosis-treatment-and-steps-to-take` | niams | ("oa",) |
| `https://medlineplus.gov/arthritis.html` | medlineplus | () |
| `https://medlineplus.gov/rheumatoidarthritis.html` | medlineplus | ("ra",) |
| `https://medlineplus.gov/osteoarthritis.html` | medlineplus | ("oa",) |
| `https://medlineplus.gov/assistivedevices.html` | medlineplus | () |
| `https://medlineplus.gov/chronicpain.html` | medlineplus | () |

**Extraction rules** (checked against the live pages on 2026-12-11):
- **NIAMS:** the root is `<main>`. The title is the `h1`. Each `h2` or `h3` starts a section, and text before the first heading belongs to a section headed by the title. Text comes from `p` and `li` elements (list items prefixed `- `). Stop at the first `h4` whose text is `Learn About Research` or `Related Information` (link lists).
- **MedlinePlus:** the title is the page's `h1`. The root is `#topic-summary`: only the summary is taken, never the link lists below it. Each `h3` starts a section; text before the first `h3` is headed by the title.
- **Both:** replace non-breaking spaces with spaces, collapse whitespace, drop empty paragraphs and sections. A missing root raises `ExtractionError("no main content found")`.

**Chunking rules:** one chunk per section when it has at most `max_words` words. Otherwise, split at paragraph boundaries into chunks of at most `max_words` words, and split a single paragraph longer than `max_words` at sentence ends (`. `). Every chunk keeps its section's heading. Positions count from 0 across the whole page.

- [ ] **Step 1: Write the failing tests.** Use short inline HTML strings shaped like the real pages (no network):
  - `test_niams_sections_follow_h2_and_h3`: `<main><h1>Rheumatoid Arthritis</h1><p>Intro.</p><h2>Overview of Rheumatoid Arthritis</h2><p>A.</p><h3>What happens?</h3><ul><li>B</li></ul></main>` gives title `"Rheumatoid Arthritis"`, headings `["Rheumatoid Arthritis", "Overview of Rheumatoid Arthritis", "What happens?"]` (non-breaking space normalized), and the third section's paragraphs `("- B",)`.
  - `test_niams_stops_at_related_links`: content after `<h4>Learn About Research</h4>` is absent.
  - `test_medlineplus_takes_only_the_summary`: text outside `#topic-summary` (a "Start Here" `h2` with links) is absent; each `h3` inside is a section.
  - `test_page_without_main_content_is_refused`: `extract_page("<html></html>", "niams")` raises `ExtractionError`.
  - `test_word_count_counts_every_section`.
  - `test_short_section_is_one_chunk` and `test_long_section_splits_at_paragraphs` (three 150-word paragraphs give 2 chunks: 300 words, then 150).
  - `test_one_huge_paragraph_splits_at_sentences` (a 700-word paragraph gives chunks of at most 300 words, each ending at a sentence end).
  - `test_positions_count_across_the_page`.
  - `test_embedding_text_puts_title_and_heading_first`.

- [ ] **Step 2: Run them and see them fail.**

Run: `uv run pytest tests/test_library_extract.py tests/test_library_chunking.py --no-cov`
Expected: FAIL, `ModuleNotFoundError: embr_api.library`.

- [ ] **Step 3: Add `beautifulsoup4`** (`uv add beautifulsoup4`; use the built-in `html.parser`, so no compiled parser is needed) **and implement** `pages.py`, `extract.py` and `chunking.py` with the signatures above.

- [ ] **Step 4: Run the tests and see them pass.** Same command. Expected: PASS.

- [ ] **Step 5: Check the rules against the live pages, by hand (not in CI).** A short throwaway script in the session's scratchpad (not the repo) fetches each `GUIDE_PAGES` address with the fixed User-Agent, runs `extract_page`, and prints title, headings and word count. Expected: every page has at least 100 words, and no heading is a link list or menu. Fix the rules if not.

- [ ] **Step 6: Checkpoint.** Commit section: `added reading and chunking for guide pages`.

---

### Task 3: Voyage embeddings

**Files:**
- Modify: `apps/api/pyproject.toml` (add `voyageai`), `apps/api/uv.lock`
- Modify: `apps/api/src/embr_api/core/config.py`
- Modify: `apps/api/.env.example`
- Create: `apps/api/src/embr_api/library/embeddings.py`
- Create: `apps/api/tests/fakes.py`
- Test: `apps/api/tests/test_embeddings.py`

**Interfaces:**
- Produces (`config.py`, new `Settings` fields): `voyage_api_key: SecretStr | None = None` (env `EMBR_VOYAGE_API_KEY`), `embedding_model: str = "voyage-4"` (env `EMBR_EMBEDDING_MODEL`).
- Produces (`embeddings.py`): frozen dataclass `EmbeddingBatch(vectors: list[list[float]], tokens: int)`; `class EmbeddingError(Exception)`; a `Protocol` `Embedder` with attribute `model: str` and methods `async def embed_documents(self, texts: Sequence[str]) -> EmbeddingBatch` and `async def embed_query(self, text: str) -> EmbeddingBatch`; `class VoyageEmbedder` implementing it, built as `VoyageEmbedder(api_key: str, model: str, client: Any | None = None)`; `BATCH_SIZE = 128`.
- Produces (`tests/fakes.py`): `FakeEmbedder` (an `Embedder`, `model = "fake-embedder"`). It is deterministic: each lowercase word is hashed (with `hashlib`, never the built-in `hash`) to one of 1,024 positions, and the vector is normalized. Texts sharing words land close together. It records every call in `calls: list[tuple[str, list[str]]]` as `("document" | "query", texts)`.

- [ ] **Step 1: Write the failing tests** with a fake Voyage client object whose `async def embed(texts, model, input_type, output_dimension)` returns an object with `.embeddings` and `.total_tokens`:
  - `test_documents_are_embedded_as_documents`: the client got `input_type="document"`, `model="voyage-4"`, `output_dimension=1024`.
  - `test_query_is_embedded_as_a_query`.
  - `test_long_lists_go_in_batches_of_128`: 300 texts make 3 client calls (128, 128, 44); vectors come back in input order; tokens are summed.
  - `test_wrong_vector_length_is_refused`: a returned 3-number vector raises `EmbeddingError`.
  - `test_fake_embedder_is_deterministic_and_puts_similar_texts_close`: same text gives the same vector; "stiff hands in the morning" is closer to "morning stiffness in the hands" than to "knee replacement surgery".
  - `test_settings_read_the_voyage_key` (from `EMBR_VOYAGE_API_KEY`, and it never shows in `repr(settings)`).

- [ ] **Step 2: Run them and see them fail.**

Run: `uv run pytest tests/test_embeddings.py --no-cov`
Expected: FAIL on import.

- [ ] **Step 3: Implement.** `uv add voyageai`. `VoyageEmbedder` uses `voyageai.AsyncClient(api_key=...)` when `client` is `None`; if the installed SDK has no async client, wrap `voyageai.Client.embed` with `asyncio.to_thread`. Add the two settings to `.env.example` with comments, like the others (`EMBR_VOYAGE_API_KEY=` empty, `EMBR_EMBEDDING_MODEL=voyage-4`). If strict mypy can't see types for `voyageai` or `pgvector`, add a `[[tool.mypy.overrides]]` with `ignore_missing_imports = true` for just those modules.

- [ ] **Step 4: Run the tests and see them pass.** Same command. Expected: PASS.

- [ ] **Step 5: Checkpoint.** Commit section: `added voyage embeddings`.

---

### Task 4: The loader and search

**Files:**
- Modify: `apps/api/pyproject.toml` (move `httpx` from dev to runtime dependencies), `apps/api/uv.lock`
- Create: `apps/api/src/embr_api/repositories/library.py`
- Create: `apps/api/src/embr_api/library/loader.py`
- Create: `apps/api/src/embr_api/library/load_guides.py` (the command)
- Test: `apps/api/tests/test_library_search.py`, `apps/api/tests/test_library_loader.py`

**Interfaces:**
- Consumes: Task 1's models, Task 2's `GuidePage`, `SOURCE_NAMES`, `extract_page`, `ExtractionError`, `chunk_page`, `embedding_text`, and Task 3's `Embedder`, `VoyageEmbedder`, `FakeEmbedder`.
- Produces (`repositories/library.py`):
  - frozen dataclass `NewChunk(position: int, heading: str, text: str, embedding: list[float])`
  - frozen dataclass `GuideState(content_hash: str, embedding_models: frozenset[str])`
  - frozen dataclass `ChunkHit(chunk_id: uuid.UUID, url: str, title: str, source: str, heading: str, text: str, distance: float)`
  - `async def guide_state(session: AsyncSession, url: str) -> GuideState | None`
  - `async def save_guide(session: AsyncSession, *, page: GuidePage, title: str, content_hash: str, chunks: Sequence[NewChunk], embedding_model: str) -> None`: upsert the document by `url` (kind `guide`, source from `SOURCE_NAMES`, conditions from the page), delete its old chunks, insert the new ones. Doesn't commit.
  - `async def remove_guides_except(session: AsyncSession, urls: Collection[str]) -> int`: deletes `kind = 'guide'` documents whose URL isn't listed, and returns how many.
  - `async def search_chunks(session: AsyncSession, *, embedding: Sequence[float], model: str, limit: int = 5) -> list[ChunkHit]`: only chunks whose `embedding_model == model`, closest first by cosine distance, joined to their document.
- Produces (`loader.py`):
  - `Fetch = Callable[[str], Awaitable[str]]`; `USER_AGENT = "Mozilla/5.0 (compatible; library-loader/0.1)"`; `MIN_PAGE_WORDS = 100`
  - `def make_fetch(client: httpx.AsyncClient) -> Fetch` (20-second timeout, follows redirects, raises on non-2xx)
  - frozen dataclass `LoadReport(added: list[str], updated: list[str], unchanged: list[str], removed: int, failed: dict[str, str], tokens: int)`
  - `async def load_guides(session_factory: async_sessionmaker[AsyncSession], *, pages: Sequence[GuidePage], fetch: Fetch, embedder: Embedder) -> LoadReport`
- Produces (`load_guides.py`): `def build_embedder(settings: Settings) -> Embedder` and `def main() -> int`, runnable as `uv run python -m embr_api.library.load_guides`.

**Loader rules, per page, each page in its own transaction:**
1. Fetch, then extract. An `ExtractionError`, a fetch error, or fewer than `MIN_PAGE_WORDS` words means: record it in `failed[url]` with a short reason, leave the stored page untouched, and move on.
2. `content_hash` is the SHA-256 of the title plus every section's heading and paragraphs, joined with newlines.
3. If the stored state has the same hash **and** its `embedding_models == {embedder.model}`, the page is `unchanged`: no embedding call.
4. Otherwise chunk it, embed `embedding_text(title, chunk)` for every chunk in one `embed_documents` call, `save_guide`, commit. It counts as `added` or `updated`.
5. Only if `failed` is empty at the end, `remove_guides_except(all listed URLs)`.

**The command (`main`):**
- If `settings.voyage_api_key` is `None`, print `EMBR_VOYAGE_API_KEY isn't set. Add it to apps/api/.env first.` and return `2`, before any fetch or database work.
- Otherwise print which database it's loading: `local` when the host is `localhost` or `127.0.0.1`, else `online`. Never print the address.
- Run `load_guides`, print one line per added, updated, unchanged and failed page, the number removed, and `Voyage tokens used: N`.
- Return `1` if anything failed, else `0`.

- [ ] **Step 1: Write the failing search tests** (`test_library_search.py`). Insert documents and chunks directly with small hand-made vectors, using 1,024-number vectors with a 1 in one position:
  - `test_closest_chunks_come_first`
  - `test_limit_is_respected`
  - `test_only_chunks_from_the_current_model_are_searched` (Review Focus 3)
  - `test_hits_carry_their_page_title_source_and_address`

- [ ] **Step 2: Write the failing loader tests** (`test_library_loader.py`). Use `FakeEmbedder`, a fake `fetch` backed by a `dict[url, html]` (missing URL raises `httpx.HTTPError`), and two small `GuidePage`s with inline HTML of more than 100 words:
  - `test_new_pages_are_added_with_their_chunks`: report `added` lists both; chunks exist with `embedding_model == "fake-embedder"`.
  - `test_unchanged_pages_are_not_embedded_again`: a second run reports `unchanged`, and `FakeEmbedder.calls` didn't grow.
  - `test_changed_page_replaces_its_chunks`: edited HTML reports `updated`; old chunk text is gone.
  - `test_new_embedding_model_re_embeds_unchanged_pages`: a second `FakeEmbedder` with `model = "fake-2"` reports `updated` (Review Focus 3).
  - `test_page_with_too_little_text_is_refused_and_kept`: the stored page survives a re-run where its HTML has 20 words; `failed` names it (Review Focus 1).
  - `test_unlisted_pages_are_removed_when_everything_loaded`.
  - `test_nothing_is_removed_when_a_page_failed`: one page's fetch raises, and an unlisted stored page is still there (Review Focus 2).
  - `test_command_stops_without_a_voyage_key`: with no key, `main()` returns `2`, prints the message, and the patched fetch was never called (Review Focus 5).
  - `test_command_reports_and_returns_1_on_failure` and `test_command_returns_0_when_all_loaded` (patch `build_embedder` to return `FakeEmbedder`, and patch `make_fetch`; the settings point at the test database).

- [ ] **Step 3: Run them and see them fail.**

Run: `uv run pytest tests/test_library_search.py tests/test_library_loader.py --no-cov`
Expected: FAIL on import.

- [ ] **Step 4: Implement** the repository, loader and command with the signatures and rules above. Move `httpx` to runtime dependencies (`uv add httpx`, then remove it from the dev group).

- [ ] **Step 5: Run the whole API suite.**

Run: `pnpm --filter @embr/api test`
Expected: PASS, coverage ≥ 90%.

- [ ] **Step 6: Checkpoint.** Commit section: `added the guide loader and search`.

---

### Task 5: Load the library locally, and draft the test questions

This task needs Ryan's Voyage key (Task 0) and his review.

**Files:**
- Create: `apps/api/bench/__init__.py`
- Create: `apps/api/bench/data/retrieval_questions.jsonl`

- [ ] **Step 1: Ryan reviews the page list** in `library/pages.py` (Task 2's table). He may add or remove pages before anything is loaded.

- [ ] **Step 2: Load the library into the local database.**

Run: `pnpm db:up && pnpm db:migrate`, then in `apps/api`: `uv run python -m embr_api.library.load_guides`
Expected: `local`, 10 `added` lines, `Voyage tokens used:` around 15,000, exit code 0.

- [ ] **Step 3: Draft the questions.** The assistant reads the loaded chunks (`SELECT d.url, d.title, c.heading, c.text FROM library_chunks c JOIN library_documents d ON d.id = c.document_id ORDER BY d.url, c.position`). It writes about 150 questions, worded the way a person with arthritis would ask (plain, often first person, sometimes vague). They are spread over every page and section, about 3 per chunk. Each line is JSON: `{"id": "q001", "question": "...", "answers": [["<url>", "<heading>"]]}`. Questions answered by more than one page list every page. No personal medical decisions (those belong to benchmark v1's safety set).

- [ ] **Step 4: Ryan reviews every question.** He opens the file in VS Code, deletes or rewrites any that are unclear, unrealistic or wrongly labelled, and says when he's done.
Expected: at least 120 questions kept.

- [ ] **Step 5: Checkpoint.** Commit section: `added retrieval test questions`.

---

### Task 6: The retrieval benchmark, in CI

**Files:**
- Create: `apps/api/bench/retrieval.py`
- Create: `apps/api/bench/make_fixtures.py`
- Create: `apps/api/tests/fixtures/library/retrieval.json.gz` (made by `make_fixtures.py`)
- Modify: `apps/api/pyproject.toml` (`[tool.pytest.ini_options]` gains `pythonpath = ["."]`, so tests can import `bench`)
- Modify: `apps/api/package.json` (`typecheck` becomes `uv run mypy src tests bench`)
- Create: `docs/benchmark.md`
- Modify: `docs/testing.md` (the new test files, in "Every test, and what it protects"), `docs/deploy.md` (new section "Loading the library")
- Test: `apps/api/tests/test_bench_retrieval.py`, `apps/api/tests/test_retrieval_benchmark.py`

**Interfaces:**
- Consumes: `search_chunks`, `ChunkHit`, `NewChunk`, the models, `Settings`, `VoyageEmbedder`.
- Produces (`bench/retrieval.py`):
  - `Answer = tuple[str, str]  # (url, heading)`
  - `def recall_at_k(ranked: Sequence[Answer], answers: Collection[Answer], k: int) -> float`: `1.0` if any of the first `k` is an answer, else `0.0`
  - `def reciprocal_rank(ranked: Sequence[Answer], answers: Collection[Answer], cutoff: int = 10) -> float`: `1/rank` of the first answer within `cutoff`, else `0.0`
  - frozen dataclasses `FixtureChunk(url, title, source, heading, position, text, embedding)`, `FixtureQuestion(id, question, answers: tuple[Answer, ...], embedding)`, `RetrievalFixture(model: str, dimensions: int, chunks: tuple[FixtureChunk, ...], questions: tuple[FixtureQuestion, ...])`
  - `def load_fixture(path: Path) -> RetrievalFixture`; `FIXTURE_PATH` (to the `.json.gz` above)
  - `async def load_fixture_into_db(session: AsyncSession, fixture: RetrievalFixture) -> None` (replaces all guide documents with the fixture's)
  - frozen dataclass `RetrievalScores(recall_at_5: float, mrr_at_10: float, questions: int, misses: tuple[str, ...])`, where `misses` holds the ids of questions with no answer in the top 5
  - `async def score_retrieval(session: AsyncSession, fixture: RetrievalFixture) -> RetrievalScores`, which searches with each question's saved embedding, `limit=10`
  - `RECALL_AT_5_FLOOR: float` and `MRR_AT_10_FLOOR: float` (set in Step 6)
  - `def main() -> int`: scores the **local** database's library with the fixture's saved question embeddings (no API calls), and prints both scores and each miss with the question and its top 3 headings
- Produces (`bench/make_fixtures.py`): `def main() -> int`, run by hand. It reads the local library (current model's chunks) and `bench/data/retrieval_questions.jsonl`, and checks that every labelled `(url, heading)` exists in the library; if not, it prints each bad label and returns `1`. It embeds the questions with `input_type="query"` and writes the fixture, with numbers rounded to 6 decimals and gzipped.

- [ ] **Step 1: Write the failing unit tests** (`test_bench_retrieval.py`):
  - `test_recall_counts_a_hit_in_the_top_k`
  - `test_recall_misses_beyond_k`
  - `test_reciprocal_rank_of_third_place_is_a_third`
  - `test_reciprocal_rank_is_zero_past_the_cutoff`
  - `test_any_listed_answer_counts`

- [ ] **Step 2: Run them, see them fail, implement the scoring functions, run them and see them pass.**

Run: `uv run pytest tests/test_bench_retrieval.py --no-cov`
Expected: FAIL, then PASS.

- [ ] **Step 3: Implement `load_fixture`, `load_fixture_into_db`, `score_retrieval`, `main` and `make_fixtures.py`.**

- [ ] **Step 4: Make the fixture** (uses Voyage; run by hand, in `apps/api`).

Run: `uv run python -m bench.make_fixtures`
Expected: `wrote tests/fixtures/library/retrieval.json.gz`, the number of chunks and questions, exit code 0. A bad label means fixing `retrieval_questions.jsonl` (with Ryan) and running again.

- [ ] **Step 5: Measure the first scores.**

Run: `uv run python -m bench.retrieval`
Expected: both scores and the misses. Record them in `docs/benchmark.md`: what's measured and why, how to run it, and a results table (date, embedding model, questions, recall at 5, MRR at 10).

- [ ] **Step 6: Write the CI test** (`test_retrieval_benchmark.py`), then set the floors.
  - `test_fixture_matches_the_library_settings`: `fixture.model == Settings().embedding_model`, and `fixture.dimensions == EMBEDDING_DIMENSIONS`.
  - `test_search_still_finds_the_right_pages`: loads the fixture into the test database and asserts `scores.recall_at_5 >= RECALL_AT_5_FLOOR` and `scores.mrr_at_10 >= MRR_AT_10_FLOOR`.
  - Set each floor to the first measured score minus 0.03, rounded down to two decimals, with a comment giving the date and the measured value.

- [ ] **Step 7: Update the docs.**
  - `docs/testing.md`: the new test files.
  - `docs/deploy.md`, section "Loading the library": when to run it (after the deploy that applies migration 0004, and whenever `pages.py` changes), and the Neon command. Ryan first adds `EMBR_VOYAGE_API_KEY` to `.env.production` himself, then runs `uv run --env-file .env.production python -m embr_api.library.load_guides` in `apps/api`. Also what it prints, and that it is safe to repeat.

- [ ] **Step 8: Run every check.**

Run: `pnpm check`, then `pnpm build`
Expected: everything passes (Docker Desktop running). Report plainly what passed and what failed.

- [ ] **Step 9: Checkpoint.** Commit sections: `added the retrieval benchmark`, plus `added ask embr design and to-dos` for `docs/ai-informant-design.md`, this plan, `TODO.md` and `DONE.md`. Show Ryan every changed file, grouped by section, and wait for "make the commits". He pushes and opens the pull request himself.

---

### After merge (Ryan)

1. The deploy applies migration 0004 on Neon automatically.
2. Ryan adds `EMBR_VOYAGE_API_KEY` to `apps/api/.env.production` and runs the loader against Neon, using the command in `docs/deploy.md`.
3. Expected: `online`, 10 `added`, exit code 0. Nothing changes on the website yet. The chat comes in pull request 3.
