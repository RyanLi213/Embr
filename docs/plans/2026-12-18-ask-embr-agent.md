# Ask Embr step 3: the agent version of the daily job Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the daily job a second way, as an agent that picks its own searches and follows leads, run it alongside the fixed job, and score the two against each other on the same days.

**Architecture:** A LangGraph graph in `embr_api/news/agent/`: a "think" step calls Haiku (plain Anthropic SDK) with web search and three of our own tools; a "tools" step runs ours; a router loops until Haiku finishes or a budget runs out. Pages reach the agent only as step 2's checked form, never as raw text. Its finds go to `agent_news_items`, which no user ever sees. It runs inside the same Cloud Run job, after the fixed job, behind a setting. A benchmark script compares the two runs of each day.

**Tech Stack:** LangGraph (`StateGraph`, `START`, `END`, `GraphRecursionError`; no LangChain), Anthropic SDK (tool use, web search tool), step 2's download, reader and repositories, pytest + Testcontainers.

**Spec:** `docs/ai-informant-design.md`, "The agent version (step 3)" and "The benchmark" (step 3 adds). Decided 2026-12-18: LangGraph, run in our own Cloud Run job. Builds on step 2's plan, `docs/plans/2026-12-18-ask-embr-whats-new.md`; update this plan if step 2's names change while it's built.

## Changes from the design (Ryan approves these with the plan)

1. **A fourth tool, `read_page`.** The design lists web search, check the library and save an item. Reading goes through step 2's tool-less reader as its own tool, so the agent never sees a page's raw text, and hidden instructions in pages can't steer its searches or saves.

## Global Constraints

- Starts once step 2 is merged and its first live morning run has passed (changed 2026-12-18: the agent runs right after the fixed job each morning, so the comparison builds up day by day once both exist).
- Decide when step 3 starts: whether the agent also gets step 2's PubMed and feed finders (`news/pubmed.py`, `news/feeds.py`) as tools, since step 2 now finds research and news through them (added 2026-12-18).
- Model: `claude-haiku-5-5`. Per run: at most 15 searches, 40 graph steps (`recursion_limit`), $0.30; whichever comes first ends the run cleanly, with what's saved so far.
- The agent never sees page text: its `read_page` tool returns step 2's checked form (summary, tags, keep verdict), made by the tool-less reader. Hidden instructions in a page can still only affect that form.
- `save_item` only saves an address that `read_page` checked and kept in this run.
- Finds go to `agent_news_items` only: never to `library_documents`, never on a screen.
- Off unless `EMBR_NEWS_AGENT=on`, so it can be switched off without a deploy (Terraform variable).
- LangGraph only, without LangChain (`uv add langgraph`: small, quick).
- No test calls Claude or the internet.

## Review Focus

1. The agent loops (searches the same thing again and again): the search and step budgets end it, and the run is logged as stopped by its budget, with what it saved. (Task 3 test.)
2. A tool fails (download refused, reader refusal, unknown address passed to `save_item`): the tool returns an error result to the agent instead of crashing the run. (Task 2 test.)
3. Claude itself fails mid-run (rate limit, 500): the run ends, is logged with the error kind, and the job still exits 0 because the fixed job already ran. (Task 4 test.)
4. The agent tries to save something it never read, or that the reader dropped: refused with a reason. (Task 2 test.)
5. `pause_turn` from a long web search: sent back unchanged, not treated as finished. (Task 3 test.)

---

### Task 0: Branch

- [ ] After step 2's pull request merges and its first live run has passed: `git checkout main && git pull && git checkout -b feature/ask-embr-agent`. Then `cd apps/api; uv add langgraph`.

### Task 1: The agent's table

**Files:** Create `migrations/versions/0008_add_agent_news.py`, `src/embr_api/models/agent_news.py`; Test `tests/test_agent_news_table.py`

**Interfaces:** `AgentNewsItem`: `id`, `run_id` (FK `collection_runs.id`, cascade delete), `url`, `title`, `site`, `summary`, `news_kind`, `conditions`, `joints`, `topics`, `published_on | None`, `created_at`; unique (`run_id`, `url`). Runs use `collection_runs.kind = 'agent'` (step 2's check already allows it).

- [ ] Failing tests: the same address twice in one run is refused; deleting the run deletes its items. Implement, PASS.

### Task 2: The agent's tools

**Files:** Create `src/embr_api/news/agent/__init__.py`, `src/embr_api/news/agent/tools.py`; Test `tests/test_agent_tools.py`

**Interfaces:**
- `TOOL_DEFINITIONS: list[ToolParam]`: `check_library(url)` ("already known?"), `read_page(url)` (returns the checked form as JSON: kept, reason, summary, kind, tags), `save_item(url)`; plus the web search server tool with step 2's `ALLOWED_SITES` and `max_uses: 3`.
- `class AgentTools(session_factory, reader: Reader, download: Download, run_id, today)` with `async run(name: str, tool_input: dict[str, Any]) -> tuple[str, bool]` (result text, is_error). Remembers the forms it checked this run.

- [ ] Failing tests: `check_library` says known for a kept and a dropped item; `read_page` on a refused download returns an error result; `read_page` returns the checked form only (no page text in it); `save_item` for an unread or dropped address is refused with a reason; a saved item lands in `agent_news_items`; an unknown tool name is an error result.
- [ ] Implement, PASS.

### Task 3: The graph

**Files:** Create `src/embr_api/news/agent/graph.py`; Test `tests/test_agent_graph.py`

**Interfaces:**
- `AgentState(TypedDict)`: `messages: Annotated[list[MessageParam], operator.add]`, `searches: int`, `usage: Usage` (summed), `stopped_by: str | None`.
- `build_graph(think: Think, tools: AgentTools, limits: AgentLimits) -> CompiledStateGraph`: nodes `think` and `tools`; `START → think`; router after `think`: `tool_use` → `tools`, `pause_turn` → `think`, else `END`; over the search or cost limit → `END` with `stopped_by`. `tools → think`.
- `Think = Callable[[list[MessageParam]], Awaitable[Message]]`; the real one calls `messages.create` with `AGENT_SYSTEM` (the goal: find new, useful items from the past 7 days for people living with arthritis, using the topic list as a starting point; check the library before reading; read before saving), `TOOL_DEFINITIONS`, `output_config={"effort": "low"}`.
- `run_agent(...) -> AgentReport(saved, searches, usage, cost, stopped_by, error)`: `ainvoke` with `{"recursion_limit": 40}`; `GraphRecursionError` → `stopped_by = "steps"`.

- [ ] Failing tests with a scripted `think` (a list of replies): search → check → read → save → finish saves one item; a `pause_turn` reply is continued with the same message; a `think` that never stops ends at the step limit with `stopped_by = "steps"`; searches past 15 end it with `stopped_by = "searches"`; cost past $0.30 ends it with `stopped_by = "cost"`; tool results go back with the right `tool_use_id`.
- [ ] Implement, PASS.

### Task 4: Running it in the job

**Files:** Modify `src/embr_api/news/collect.py` (after the fixed job, when `settings.news_agent` is on), `src/embr_api/core/config.py` (`news_agent: Literal["on", "off"] = "off"`), `infra/collect.tf` and `infra/variables.tf` (`news_agent`, default `"off"`), `docs/deploy.md`; Test `tests/test_news_collect.py`

- [ ] Failing tests: with the setting off, no agent run; on, an `agent` run row is logged with its counts, cost and `stopped_by`; the agent failing (Claude error) is logged and the job still exits 0; fake AI mode gets a scripted fake agent.
- [ ] Implement, PASS. Ryan turns it on with `news_agent = "on"` in `terraform.tfvars` and `terraform apply`.

### Task 5: The comparison

**Files:** Create `bench/agent_vs_fixed.py`; Modify `bench/news_labels.py` (labels agent items too), `docs/benchmark.md`; Test `tests/test_bench_agent.py`

For each day both ran: items each found, items both found, good items (Ryan's labels), wrongly kept (labelled drop but kept), cost and time. Prints a table per day and in total; results to `bench/results/agent-vs-fixed-<date>.json`.

- [ ] Failing tests on hand-made runs: overlap and per-approach counts; an unlabelled item counted as unlabelled, not as good or bad; cost and time totals.
- [ ] Implement, PASS.

### Task 6: First real runs and docs

- [ ] Run both locally on 3 days (about $0.45 a day together), Ryan labels the agent's new items (`bench.news_labels`), run `bench.agent_vs_fixed`, results in `docs/benchmark.md`.
- [ ] `docs/testing.md`, the design's status line (the "where the agent runs" decision: our Cloud Run job), `TODO.md` / `DONE.md`.
- [ ] `pnpm check` and `pnpm --filter @embr/api typecheck` → pass.

## Not in this PR

- Showing the agent's finds to anyone; replacing the fixed job (only if the comparison says so, as its own decision).
- Anthropic's hosted agents; LangChain; a checkpointer (each run starts fresh).

## Suggested commits

1. added the agent news table
2. added the agent's tools
3. added the news agent graph
4. added the agent to the daily job
5. added the agent comparison
6. added the first agent results
7. added the step 3 plan
