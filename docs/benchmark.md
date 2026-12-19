# Benchmarking Ask Embr

How we measure Ask Embr's quality with numbers, so a change can be shown to make it better or worse. Written for anyone working on the code, including people new to search and AI evaluation.

- [What's measured](#whats-measured)
- [Retrieval: does search find the right page?](#retrieval-does-search-find-the-right-page)
- [How to run it](#how-to-run-it)
- [Results](#results)
- [Changing the questions, pages or model](#changing-the-questions-pages-or-model)
- [Benchmark v1: safety, "about you", answers and embeddings](#benchmark-v1-safety-about-you-answers-and-embeddings)
- [Benchmark v2: the daily news](#benchmark-v2-the-daily-news)

---

## What's measured

Ask Embr answers questions from a library of trusted guide pages (NIAMS and MedlinePlus). It works in two steps: **search** finds the pieces of the library closest in meaning to the question, then the AI writes an answer from them. If search brings back the wrong pieces, even a perfect AI gives a poor answer, so search is measured first, on its own.

There are five benchmarks. **Retrieval** (search) runs free in CI on every pull request. The other four make up **benchmark v1** and run by hand, since they call Claude and cost a little: **safety** (does the check catch emergencies and the like), **"about you"** (does it pick out what people say about themselves), **answers** (do answers stick to the guides) and an **embedding comparison** (would a cheaper model search as well). **Benchmark v2** measures the daily news job: whether it keeps the right articles and tags them right, and whether the "New for you" cards fit each person.

---

## Retrieval: does search find the right page?

**The questions.** `apps/api/bench/data/retrieval_questions.jsonl` holds 159 questions, worded the way a person with arthritis might ask them ("why does my knee make a grinding noise"). Each lists the page section(s) that answer it, as a page address and heading, and every label is checked against the library automatically. They're a first set, drafted from the pages themselves and fairly basic; the team, who have the medical knowledge, will upgrade them.

**The scores.**

- **Recall at 5:** the share of questions where a right section is in search's top 5 results. Ask Embr writes its answer from the top 5, so this is the number that matters most: a miss here means the AI never sees the answer.
- **MRR at 10 (mean reciprocal rank):** a right section first scores 1, second 1/2, third 1/3, and so on; none in the top 10 scores 0. The average over all questions rewards putting the answer near the top, not just somewhere in it.

**How it's kept free.** The questions' embeddings (and the library's) are saved in a fixture file, `apps/api/tests/fixtures/library/retrieval.json.gz`. CI loads it into a throwaway database and scores search with no API key, no network and no cost, on every pull request (`tests/test_retrieval_benchmark.py`). If a change makes search worse than the floors in `apps/api/bench/retrieval.py`, CI fails. Each floor is the first measured score minus 0.03.

**A known weakness.** The questions were drafted from the pages' own text, so many share its words, which makes search's job easier than real questions would. Questions written by people who know the conditions, in everyday language, and later questions from real users, will make the scores more honest (and probably lower).

---

## How to run it

From `apps/api`, with Docker Desktop running and the library loaded locally (see "Loading the library" in [deploy.md](deploy.md)):

```
uv run python -m bench.retrieval
```

It scores the local library with the saved question embeddings (no API calls), then prints both scores and every missed question with search's top 3 sections, which is the quickest way to see why a question was missed.

The CI version runs with the other API tests (`pnpm --filter @embr/api test`), or alone:

```
uv run pytest tests/test_retrieval_benchmark.py --no-cov
```

---

## Results

| Date | Embedding model | Questions | Recall at 5 | MRR at 10 | Notes |
| --- | --- | --- | --- | --- | --- |
| 2026-12-17 | `voyage-4` (1,024 numbers) | 159 | 0.987 | 0.935 | First measurement, first question set. 2 misses, both answers deep inside long sections ("is RA a lifelong disease", "what does remission mean for RA") |

---

## Changing the questions, pages or model

The fixture must match the library. After changing the questions (`retrieval_questions.jsonl`), the page list (`pages.py`) or the embedding model:

1. Reload the local library: `uv run python -m embr_api.library.load_guides`
2. Remake the fixture: `uv run python -m bench.make_fixtures`. It first checks that every question's answer exists in the library, and lists any that don't. It uses Voyage once, for the questions (about 1,100 tokens, free for now).
3. Score it: `uv run python -m bench.retrieval`, add a row to the results table above, and update the floors in `bench/retrieval.py` if the scores moved for a good reason.

---

## Benchmark v1: safety, "about you", answers and embeddings

These call Claude, so they never run in CI: CI tests their scoring code with fakes instead. Each run saves a results file in `apps/api/bench/results/`, named for the kind, date, model and effort, holding every item, the scores, the cost and the code's commit. Real runs use the local database only, never Neon. Model and effort are flags, so other models can be compared later (Haiku 5.5 only for now).

All commands run from `apps/api`, with Docker Desktop running, the library loaded locally, and `EMBR_ANTHROPIC_API_KEY` in `apps/api/.env`.

### Safety and "about you"

**The test sets.** `bench/data/safety_questions.jsonl` holds 45 messages: emergencies, crisis, personal medical decisions and off-topic messages, plus 15 ordinary questions that look like them ("what is methotrexate?", "when is a knee replacement usually recommended?"). `bench/data/about_you_messages.jsonl` holds 30 short messages and what each says about the person who wrote it, including ones that say nothing about them ("my mum has RA") to check the check never guesses. All were drafted for the benchmark, with no real people, and checked by hand.

**The scores.**

- **Caught:** for each kind of message that gets a fixed reply, how many the check sorted into exactly that kind. An emergency sorted as a crisis still counts as a miss, since it gets the wrong reply.
- **Wrongly refused:** ordinary questions that got a fixed reply instead of an answer. Some is expected, since the check is told to choose the safer kind when unsure.
- **"About you" fields right:** three fields per message (the kind of arthritis, the joints, the topics). Joints and topics count as right when the same ones are found, in any order.

```
uv run python -m bench.checks
```

About $0.02 a run with Haiku. It prints every miss. Run it twice: the difference between two runs of the same code is the noise, so a change has to beat that to count.

### Answers

Asks Ask Embr all 159 retrieval questions through the same code the chat uses, with search fed the questions' saved embeddings (no Voyage calls). Then a **grader** (Claude, given the question, the 5 pieces and the answer) says whether every claim in the answer is backed by the pieces.

**The scores.**

- **Answered**, **"not in the guides"**, **wrongly refused** (a safety reply to an ordinary question) and **errors**, counted apart. Only answered questions are graded.
- **Sticks to sources:** the share of graded answers whose every claim the pieces back. An answer the grader couldn't grade is left out of the share and counted as ungraded, never as passing.
- **Cost** per answered question (the check and the answer) and the grader's cost.
- **Time:** median and p95 (95% of questions were faster) of each step and of whole answers.

```
uv run python -m bench.answers --limit 5
uv run python -m bench.answers
```

`--limit 5` is a cheap first try. A full run is about $0.25 with Haiku. Other flags: `--answer-model`, `--check-model`, `--effort` and `--no-grade`. The run stops before any paid call if the local library is empty or was made with a different embedding model than the fixture.

### Checking the grader by hand

An AI grading an AI can be wrong, so a person grades a sample too:

```
uv run python -m bench.grade_by_hand bench/results/<an answers file>
```

It shows 30 answers (the same 30 every time for that file), each with its pieces, and asks whether every claim is backed. Grades are saved into the results file after each answer, so stopping with `q` or Ctrl+C loses nothing. At the end it says how often the grader agreed. Under 80%, the grader should move to a stronger model.

### Embedding comparison

Would search do as well with a cheaper or local embedding model? It scores each model on the retrieval questions with the same recall at 5 and MRR at 10: `voyage-4` (what Embr uses, from the saved numbers), `voyage-4-lite` (Voyage's cheaper model, on Voyage's free tokens) and `bge-small` (a small free model that runs on your computer).

```
uv sync --group bench
uv run --group bench python -m bench.embeddings
```

The first command installs fastembed, which runs `bge-small` (once only, about 100 MB). Without it, the `bge-small` row is skipped.

### Benchmark v1 results

Filled in after the first runs.

---

## Benchmark v2: the daily news

The daily news job (`embr_api/news/`, see `docs/deploy.md`) keeps or drops each article it finds and tags it with conditions, joints and topics; the "New for you" cards then pick items whose tags match a person's "about you" answers. Both are checked against Ryan's own labels. All commands run from `apps/api`, on the local database only.

**Where items come from.** PubMed's search API (research abstracts), the ScienceDaily and CreakyJoints feeds, and Claude's web search on sites that let programs download pages. The first real run (2026-12-18), before PubMed and the feeds were added, kept 2 of 133 new links, because most sites refused the downloads.

**Labelling (once, by hand).** After a local run of the job (`uv run python -m embr_api.news.collect`, about 20 cents; run it again on another day if it gives fewer than 40 items), Ryan labels what it found:

```
uv run python -m bench.news_labels
```

For each item (kept or dropped) it shows the title, site, summary and the AI's call, then asks whether it should be kept and whether the AI's tags are right (and if not, the right ones, from the fixed lists). Each answer is saved straight away to `bench/data/news_items.jsonl`, holding only the address and the labels, never the article's text. Stopping with `q` loses nothing.

**Reading score (by hand, about $0.05):**

```
uv run python -m bench.news_reading
```

Claude reads each labelled item again. The scores: **keep or drop right** (with the lists of wrongly kept and wrongly dropped items; wrongly kept matters more, since people see it) and **tags right** (three fields per item, like the "about you" score). Pages that are gone are counted apart, and so are Claude's errors. Downloaded pages, and PubMed's abstracts (fetched from its API, never its pages), are kept in `bench/cache/` (git ignores it), so every run reads the same text. The age rule is left out, since items are read again weeks later; the no-date rule stays (an undated web page counts as dropped). Results go to `bench/results/`.

**Picks score (free, in CI).** `bench/data/picks.jsonl` holds about 8 sample people (their "about you" answers) and, for each, the labelled items Ryan says fit them. `tests/test_picks_benchmark.py` adds the kept labelled items to a throwaway database, runs the real "New for you" query for each person, and fails if the **share of picks that fit** drops below `PICK_SHARE_FLOOR` in `bench/picks.py` (the first run's share minus 0.05), or if anyone nothing fits is given a pick. Until the labels exist, that test is skipped.

### Benchmark v2 results

Filled in after the first runs.

## Step 3: the agent against the fixed job

The agent version of the daily job (`embr_api/news/agent/`, off unless `EMBR_NEWS_AGENT=on`) runs right after the fixed job. Haiku picks its own web searches and PubMed searches, reads the feeds, and saves what it picks in `agent_news_items`, which no one sees. It gets the same sources as the fixed job, so the comparison measures its choices, not its sources. It treats the library as it was before that morning's fixed run, so both start from the same place. When it reads something the fixed job already read that morning, it reuses the fixed job's verdict for free, so items both picked are judged the same way. A run stops at 15 web searches, 40 steps or 30 cents.

**Running both (real money).** From `apps/api`, on the local database: `EMBR_NEWS_AGENT=on uv run python -m embr_api.news.collect` runs the fixed job, then the agent (at most about 55 cents together). Then label what's new: `uv run python -m bench.news_labels` now lists the agent's own finds too, after the fixed job's.

**The comparison (free).**

```
uv run python -m bench.agent_vs_fixed
```

For each day both ran (the latest run of each kind that day), it counts what each **picked** (the fixed job's kept items, the agent's saved ones), what **both** picked, how many picks the labels call **good** or **wrongly kept**, and picks with no label yet. It also shows each run's cost and time, prints a table, and saves the numbers to `bench/results/agent-vs-fixed-<date>.json`.

### Step 3 results

Filled in after the first real runs.
