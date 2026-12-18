# Benchmarking Ask Embr

How we measure Ask Embr's quality with numbers, so a change can be shown to make it better or worse. Written for anyone working on the code, including people new to search and AI evaluation.

- [What's measured](#whats-measured)
- [Retrieval: does search find the right page?](#retrieval-does-search-find-the-right-page)
- [How to run it](#how-to-run-it)
- [Results](#results)
- [Changing the questions, pages or model](#changing-the-questions-pages-or-model)

---

## What's measured

Ask Embr answers questions from a library of trusted guide pages (NIAMS and MedlinePlus). It works in two steps: **search** finds the pieces of the library closest in meaning to the question, then the AI writes an answer from them. If search brings back the wrong pieces, even a perfect AI gives a poor answer, so search is measured first, on its own.

So far there's one benchmark, **retrieval** (search). Answer quality, safety and "about you" scores come with benchmark v1 (see `docs/ai-informant-design.md`).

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
