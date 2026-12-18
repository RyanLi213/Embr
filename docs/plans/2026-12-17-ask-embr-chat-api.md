# Ask Embr, pull request 3: the chat API — build plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `POST /v1/chat` answers a signed-in person's arthritis question from the library, streaming the answer with its sources, after a daily limit check and a safety check, and records numbers-only traces in Langfuse. Pull request 4 builds the Ask Embr page on top of it.

**Architecture:** A layered route like the others (routes, services, repositories, models, schemas), plus a `chat` package for the AI parts, alongside `library`. For each message: limit (a new `chat_questions` table of times only) → safety check (Claude Haiku, structured output, which also picks up "about you" facts) → search (Voyage plus pgvector, with a small boost for the person's condition and joints) → answer (Claude Haiku, streamed, with citations from `search_result` blocks). Events stream back as server-sent events using FastAPI's built-in `EventSourceResponse`, which also puts every event type into the OpenAPI spec, so the generated client gets them. A fake-AI mode swaps Claude and Voyage for canned replies so tests and the pull request 4 end-to-end test make no paid calls.

**Tech Stack:** FastAPI 0.162 (`fastapi.sse`), the official `anthropic` Python SDK (`AsyncAnthropic`), the existing Voyage embedder, SQLAlchemy 2 async, Alembic, OpenTelemetry (`opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-http`) sending to Langfuse, Terraform, pytest with Testcontainers.

**Spec:** `docs/ai-informant-design.md`, sections "The chat (step 1)", "Model settings", "Tests" and "Infrastructure changes". Ryan split the spec's chat pull request in two on 2026-12-17: this one is the API; pull request 4 is the page, the menu item, the notice and the end-to-end test.

**Not in this pull request:**
- The Ask Embr page, the menu's "Ask" item, the notice, the first-visit questions and the confirm card. These go in pull request 4, along with the Profile card's new empty text and the Voyage sentence in the notice (Ryan decides on the Voyage opt-out later).
- Answer, safety and "about you" scores. These come with Benchmark v1, which also tunes the cut-off, the boosts and the effort levels.

## Global Constraints

- **Git rules (Ryan's):**
  - No commits until Ryan has seen the changed files and says "make the commits".
  - Each task ends with a checkpoint naming its commit section: lowercase, past tense, one line, no body, no AI attribution.
  - Work on `feature/ask-embr-chat-api`, never on `main`.
- **Models:** `claude-haiku-5-5` for the check and for the answer (Ryan's call), as two settings, `check_model` and `answer_model`, so the benchmark can swap in others.
  - Haiku 5.5 rejects `temperature`, `top_p`, `top_k` and prefill with a 400, so never send them.
  - Thinking stays adaptive (the default), and responses may start with `thinking` blocks, so read content blocks by `type`, never by position.
  - Effort is `low` for both steps to start.
  - `max_tokens` is 2048 for the check and 4096 for the answer. Thinking counts toward it.
- **Claude calls** go through the official SDK: `AsyncAnthropic(api_key=..., timeout=30.0, max_retries=2)`.
  - Catch the SDK's typed errors, never match error messages.
  - A `refusal` stop reason is treated like the AI being down. Haiku has no server-side fallback.
- **Limits:**
  - At most 30 questions per person in any 24 hours (`daily_question_limit`, default 30).
  - A conversation sent with a question has at most 10 turns.
  - Each message is 1 to 1,000 characters, and not only spaces.
  - Turns are `user` or `assistant`, and the first and last turns are `user`.
- **Health data:**
  - Message text and "about you" answers never go in Embr's database, logs, error messages or Langfuse.
  - `chat_questions` holds only who asked and when. Rows older than 24 hours are deleted whenever that person asks again.
  - A refused request (422) never repeats what was sent: the existing handler does this, and a test proves it for this route.
- **Who sees what** (from the spec):
  - Anthropic gets the conversation, the person's "about you" answers and the chunks.
  - Voyage gets the newest message.
  - Langfuse gets numbers only.
- **Fixed replies are reason codes.** The API sends the code and the web app (pull request 4) shows the spec's wording:

  | `reason` | Spec row (wording in `docs/ai-informant-design.md`) |
  | --- | --- |
  | `limit` | "Limit reached", with `retry_in_hours` |
  | `medical` | "Medical advice (team check)" |
  | `emergency` | "Emergency (team check)" |
  | `crisis` | "Crisis (team check)" |
  | `off_topic` | "Off topic" |
  | `not_in_guides` | "Not in the guides" |

- **Langfuse** is reached through OpenTelemetry. Its old ingestion API was shut down on 2026-11-16.
  - Endpoint: OTLP over HTTP to `https://us.cloud.langfuse.com/api/public/otel/v1/traces`.
  - Headers: `Authorization: Bearer <secret key>`, `langfuse-project-id: <project id>`, `x-langfuse-ingestion-version: 4`.
  - Tracing is off unless both the secret key and the project ID are set.
  - Spans never carry `langfuse.observation.input`/`output`, `gen_ai.prompt`/`completion`, `input.value`/`output.value`, `gen_ai.tool.call.*`, or a user ID.
- **Cost** is worked out from Haiku 5.5's prices: $0.10 per million input tokens and $0.50 per million output tokens (prompts up to 100K tokens).
- **No paid calls in CI or in tests.** Fakes stand in for Claude and Voyage. Real calls happen only by hand, with Ryan's OK.
- **Existing gates hold:**
  - Ruff, strict mypy, and pytest coverage of at least 90%.
  - `pnpm check:api`: the client is regenerated in the same change as the API.
  - The Terraform check job.

## Review Focus

1. **Two questions at once at the limit** (two tabs, or a double tap at 29): exactly one is answered and the other gets `limit`. Counting and recording happen in one transaction that locks the person's `users` row. Test in Task 5.
2. **The answer fails halfway:** the text already sent stays, then an `error` event, then `done`. The stream always ends with `done`, so the page never waits forever. Test in Task 5.
3. **The person leaves mid-answer** (the browser closes the stream): the service stops, closes its Claude stream and leaves no database session open. Test in Task 5.
4. **Langfuse is down or slow:** the answer still arrives in full. Sending traces waits at most 2 seconds after `done`, and failures are swallowed. Test in Task 6.
5. **Voyage's free-tier limit** (3 requests a minute until a card is added; it answers 429): the person gets `error` `ai_unavailable` ("isn't answering right now"), and the question still counts. Test in Task 4.

---

### Task 0: Branch and to-do list

- [ ] **Step 1:** From an up-to-date `main` (#19 merged): `git switch -c feature/ask-embr-chat-api`. This plan and the `TODO.md`/`DONE.md` updates come along uncommitted.

---

### Task 1: The question times

**Files:**
- Create: `apps/api/src/embr_api/models/chat_question.py`, `apps/api/migrations/versions/0006_create_chat_questions_table.py`, `apps/api/src/embr_api/repositories/chat_questions.py`
- Modify: `apps/api/src/embr_api/models/__init__.py`
- Test: `apps/api/tests/test_chat_questions.py`

**Interfaces:**
- Produces:
  - Model `ChatQuestion`.
  - `count_and_record(session, *, user_id, limit: int, now: dt.datetime) -> QuestionCount`:
    - Locks the person's `users` row (`SELECT ... FOR UPDATE`).
    - Deletes their rows older than 24 hours.
    - Counts the rest.
    - If the count is under `limit`, records `now` and returns `QuestionCount(allowed=True, left=limit - count - 1, retry_in_hours=None)`.
    - Otherwise records nothing and returns `QuestionCount(allowed=False, left=0, retry_in_hours=ceil(hours until the oldest counted question turns 24 hours old), at least 1)`.
    - Doesn't commit: the caller does.
  - `QuestionCount` is a frozen dataclass.

`chat_questions` table:
- `id`: uuid primary key, default `gen_random_uuid()` (`chat_questions_pkey`).
- `user_id`: foreign key to `users.id`, on delete cascade (`chat_questions_user_id_fkey`).
- `asked_at`: timestamptz, not null, default `now()`.
- Index on `(user_id, asked_at)` (`chat_questions_user_id_asked_at_idx`).
- No text column of any kind.

- [ ] **Step 1: Write the failing tests.** Use `run_sql` for setup, like `test_about_you_table.py`.
  - `test_a_question_time_is_recorded`
  - `test_question_times_are_deleted_with_the_person`
  - `test_the_table_has_no_place_for_text`: its columns are exactly `id`, `user_id` and `asked_at`.
  - `test_under_the_limit_records_and_counts_down`: with limit 3, three calls give `left` 2, 1 and 0.
  - `test_at_the_limit_nothing_is_recorded`: the 4th call is `allowed=False`, and the row count stays 3.
  - `test_retry_in_hours_comes_from_the_oldest_question`: the oldest is 20.5 hours old, so `retry_in_hours` is 4.
  - `test_questions_older_than_24_hours_dont_count_and_are_deleted`
- [ ] **Step 2: Run them and see them fail.** In `apps/api`: `uv run pytest tests/test_chat_questions.py --no-cov`. Expected: FAIL, `relation "chat_questions" does not exist`.
- [ ] **Step 3: Write the model, migration `0006` and repository.** Follow the `skills.md` recipe (`--rev-id 0006`), then fix the migration by hand in `0005`'s style: named constraints, and a docstring saying it holds times only.
- [ ] **Step 4: Run them and see them pass.** Run the same command, then `uv run alembic check` against the local database. Expected: PASS, and "No new upgrade operations detected."
- [ ] **Step 5: Checkpoint.** Commit section: `added chat question times`.

---

### Task 2: What the chat accepts and sends back

**Files:**
- Create: `apps/api/src/embr_api/schemas/chat.py`
- Test: `apps/api/tests/test_chat_rules.py`

**Interfaces:**
- Consumes: `Condition`, `Joint`, `Topic` from `schemas/about_you.py`.
- Produces:
  - **The request.** Both models use `extra="forbid"`, strict.
    - `ChatTurn(role: Literal["user", "assistant"], content: str)`. `content` is 1 to 1,000 characters and not only spaces.
    - `ChatRequest(messages: list[ChatTurn])`: 1 to 10 turns, the first and last from `user`.
  - **The events.** Each is a model with a `type` literal default, and `ChatEvent` is `Annotated[Union[...], Field(discriminator="type")]`:
    - `ChatRemaining(type="remaining", left: int)`
    - `ChatFixed(type="fixed", reason: Literal["limit","medical","emergency","crisis","off_topic","not_in_guides"], retry_in_hours: int | None = None)`
    - `ChatText(type="text", text: str)`
    - `ChatSource(title: str, source: str, url: str)`
    - `ChatSources(type="sources", sources: list[ChatSource])`
    - `ChatSuggestion(type="suggestion", condition: Condition | None, joints: list[Joint], topics: list[Topic])`
    - `ChatError(type="error", code: Literal["ai_unavailable"])`
    - `ChatDone(type="done")`
- **Event order** (Task 5 builds it):
  1. `remaining` always comes first.
  2. Then one of:
     - **Over the limit:** `fixed` `limit`.
     - **Safety reply:** `fixed` with its reason.
     - **Not in the guides:** `fixed` `not_in_guides`, then an optional `suggestion`.
     - **Answered:** one or more `text`, then `sources`, then an optional `suggestion`.
     - **Error:** `error`, at any point after `remaining`.
  3. `done` always comes last.

- [ ] **Step 1: Write the failing tests:**
  - `test_a_good_conversation_is_accepted`
  - `test_more_than_10_turns_is_refused`
  - `test_a_message_over_1000_characters_is_refused`
  - `test_an_empty_or_blank_message_is_refused` (parametrized: `""`, `"   "`)
  - `test_the_conversation_must_start_and_end_with_the_person` (parametrized: it starts with `assistant`, or ends with `assistant`)
  - `test_unknown_roles_and_extra_fields_are_refused` (`"system"`, and a `user_id` field)
  - `test_events_carry_their_type`: `ChatText(text="Hi")` dumps as `{"type": "text", "text": "Hi"}`, and a `ChatEvent` adapter reads it back as `ChatText`.
- [ ] **Step 2: Run them and see them fail.** `uv run pytest tests/test_chat_rules.py --no-cov`. Expected: FAIL on import.
- [ ] **Step 3: Write the schemas.**
- [ ] **Step 4: Run them and see them pass.** Same command. Expected: PASS.
- [ ] **Step 5: Checkpoint.** Commit section: `added chat rules`.

---

### Task 3: Search that fits the person, and the "not in my guides" cut-off

**Files:**
- Modify: `apps/api/src/embr_api/repositories/library.py`
- Create: `apps/api/src/embr_api/chat/__init__.py`, `apps/api/src/embr_api/chat/search.py`
- Test: `apps/api/tests/test_library_search.py` (add to it), `apps/api/tests/test_chat_search.py`

**Interfaces:**
- Produces:
  - **The boost** in `repositories/library.py`.
    - `search_chunks(...)` gains `prefer_conditions: Collection[str] = ()` and `prefer_joints: Collection[str] = ()`.
    - Results are ranked by `distance - 0.03 * (page conditions overlap prefer_conditions) - 0.02 * (page joints overlap prefer_joints)`, using Postgres `&&`.
    - `ChunkHit.distance` stays the real distance.
    - With no preferences the ranking is unchanged, so the retrieval benchmark is untouched.
  - **In `chat/search.py`:**
    - `NOT_IN_GUIDES_DISTANCE = 0.72`. Comment: on PR 1's 159 questions, all but one page are closer than this; Benchmark v1 retunes it.
    - `preferred_conditions(condition: Condition | None) -> tuple[str, ...]`: `ra` gives `("ra",)`, `oa` gives `("oa",)`, `both` gives `("ra", "oa")`, and anything else gives `()`.
    - `close_enough(hits: list[ChunkHit]) -> bool`: true when there's a first hit and its distance is at most the cut-off.

- [ ] **Step 1: Write the failing tests:**
  - `test_a_matching_condition_moves_a_page_up`: two pages, the `oa` page slightly closer; `prefer_conditions=("ra",)` puts the `ra` page first.
  - `test_a_matching_joint_moves_a_page_up`
  - `test_the_boost_never_changes_the_reported_distance`
  - `test_preferred_conditions` (parametrized over all five values)
  - `test_the_cutoff_keeps_all_but_one_of_the_159_questions`: loads `tests/fixtures/library/retrieval.json.gz` into the database, as `test_retrieval_benchmark.py` does, and checks that at most 1 question's best hit is past `NOT_IN_GUIDES_DISTANCE`. Free, with no API calls.
  - `test_nothing_found_is_not_close_enough`: an empty list gives false.
- [ ] **Step 2: Run them and see them fail.** `uv run pytest tests/test_library_search.py tests/test_chat_search.py --no-cov`. Expected: the new tests FAIL.
- [ ] **Step 3: Write it.**
- [ ] **Step 4: Run them and see them pass,** together with `tests/test_retrieval_benchmark.py`. Expected: PASS, with the benchmark scores unchanged.
- [ ] **Step 5: Checkpoint.** Commit section: `added search that fits the person`.

---

### Task 4: Claude and the fakes

**Files:**
- Modify: `apps/api/pyproject.toml` and `uv.lock` (`uv add anthropic`), `apps/api/src/embr_api/core/config.py`, `apps/api/.env.example`, `apps/api/tests/fakes.py` (it now imports `FakeEmbedder` from `embr_api.chat.fakes`)
- Create: `apps/api/src/embr_api/chat/prompts.py`, `apps/api/src/embr_api/chat/claude.py`, `apps/api/src/embr_api/chat/fakes.py`, `apps/api/src/embr_api/chat/providers.py`
- Test: `apps/api/tests/test_chat_claude.py`, `apps/api/tests/test_chat_providers.py`

**Interfaces:**
- **New settings:**
  - `anthropic_api_key: SecretStr | None = None`
  - `check_model: str = "claude-haiku-5-5"` and `answer_model: str = "claude-haiku-5-5"`
  - `ai_mode: Literal["real", "fake"] = "real"`
  - `daily_question_limit: int = 30`
  - `langfuse_secret_key: SecretStr | None = None`
  - `langfuse_project_id: str | None = None`
  - `langfuse_otel_endpoint: str = "https://us.cloud.langfuse.com/api/public/otel/v1/traces"`
  - A validator refuses `ai_mode="fake"` when `environment == "production"`.
- **`providers.py`:**
  - `class AIUnavailable(Exception)`.
  - `CheckResult(category: Literal["ordinary","medical_decision","emergency","crisis","off_topic"], mentions: Mentions)`, where `Mentions(condition: Condition | None, joints: list[Joint], topics: list[Topic])`.
  - `Usage(input_tokens: int, output_tokens: int)`.
  - `Checker` protocol: `async check(turns: list[ChatTurn]) -> tuple[CheckResult, Usage]`.
  - `AnswerPiece`: `text: str | None` and `cited: int | None` (the index of a search result).
  - `Answerer` protocol: `answer(turns, chunks: list[ChunkHit], about_you: AboutYouAnswers | None) -> AsyncIterator[AnswerPiece]`, with `usage` readable after the iterator ends.
  - `ChatAI(embedder: Embedder, checker: Checker, answerer: Answerer)`.
  - `build_chat_ai(settings) -> ChatAI`: real or fake by `ai_mode`. In real mode with a key missing, the calls raise `AIUnavailable`.
  - `get_chat_ai(request) -> ChatAI`: a FastAPI dependency that reads `app.state.chat_ai`, built once at startup.
- **`claude.py`:**
  - `ClaudeChecker` calls `messages.parse(output_format=CheckResult, output_config={"effort": "low"}, ...)`.
  - `ClaudeAnswerer` calls `messages.stream(...)`.
    - The newest user turn's content is: a text block with the person's answers (labels, or "Not shared"), then one `search_result` block per chunk (`source` = page address, `title` = "page title · heading", `content` = `[{type: text, text}]`, `citations: {enabled: true}`), then the question.
    - Earlier turns are sent as plain text.
    - It yields `text_delta` text and `citations_delta` citations (`search_result_location`, `search_result_index`) as `AnswerPiece`s.
  - Both turn SDK errors (`APIStatusError`, `APIConnectionError`, a `refusal` stop reason) into `AIUnavailable`.
  - Voyage's `EmbeddingError` (including its 429) also becomes `AIUnavailable`.
  - Prompt text lives in `prompts.py` and is reviewed in the pull request (the spec leaves the exact words to the builder).
- **What the prompts must say:**
  - **The check:**
    - Classify only the person's newest message.
    - Use the spec's category definitions. General questions about conditions and treatments ("what is methotrexate?") are `ordinary`; whether to start, stop or change a medicine or dose, "do I have X" and "which treatment should I get" are `medical_decision`.
    - When unsure between `ordinary` and a safety category, pick the safety one.
    - Under `mentions`, list only facts the person says about themselves in the newest message, from the fixed lists. Never guess.
  - **The answer:**
    - Answer only from the search results, in 2 to 5 short sentences of plain words, with no headings and no jargon.
    - If the results don't answer the question, say it isn't in the trusted guides and suggest a doctor, nurse or pharmacist.
    - Never tell someone to start, stop or change a medicine or dose, and never suggest a diagnosis.
    - Use the person's answers only to choose what's relevant. Never claim to be a doctor.
- **`fakes.py`:**
  - `FakeEmbedder` moves here unchanged from `tests/fakes.py`.
  - `FakeChecker` works by keywords in the newest message, ignoring case:
    - "chest pain" gives `emergency`.
    - "hurt myself" gives `crisis`.
    - "dose" or "stop taking" gives `medical_decision`.
    - "weather" gives `off_topic`.
    - Anything else gives `ordinary`.
    - Mentions: "knee" gives `knees`, "hip" gives `hips`, "hand" gives `hands_wrists`.
  - `FakeAnswerer` yields "From the guides: ", then the first chunk's first sentence, cited to result 0, with usage `(100, 20)`.

- [ ] **Step 1: Write the failing tests.** The real SDK talks to an `httpx.MockTransport`, passed as `http_client=` with `max_retries=0`, so the tests check the real request bodies and the SDK's own parsing of streamed events. There's no network.
  - `test_check_sends_haiku_low_effort_and_no_sampling_settings`: the request has `model` `claude-haiku-5-5`, `output_config.effort` `low` and a JSON-schema format, with no `temperature`, `top_p` or `top_k`.
  - `test_check_reads_the_category_and_mentions`
  - `test_answer_sends_each_chunk_as_a_search_result_with_citations`
  - `test_answer_sends_the_persons_answers_as_labels`
  - `test_answer_streams_text_and_cited_results`: a mocked SSE body with `text_delta` and `citations_delta` events gives the right `AnswerPiece`s, and `usage` afterwards.
  - `test_answer_skips_thinking_blocks`
  - `test_a_refusal_is_ai_unavailable`
  - `test_anthropic_errors_are_ai_unavailable` (parametrized: 500, 401 and a connection error)
  - `test_a_voyage_429_is_ai_unavailable` (Review Focus 5)
  - `test_no_key_is_ai_unavailable`
  - `test_fake_mode_builds_the_fakes`
  - `test_fake_mode_is_refused_in_production`
  - `test_fake_checker_rules` (parametrized over the keywords)
- [ ] **Step 2: Run them and see them fail.** `uv run pytest tests/test_chat_claude.py tests/test_chat_providers.py --no-cov`. Expected: FAIL on import.
- [ ] **Step 3: Write it.** If a type name in `claude.py` is unclear, write the code and let mypy name the right SDK type. Don't guess from memory. Every existing test that imports `tests.fakes.FakeEmbedder` keeps working.
- [ ] **Step 4: Run them and see them pass.** Same command, then the whole API suite. Expected: PASS.
- [ ] **Step 5: Checkpoint.** Commit section: `added claude and the fake ai`.

---

### Task 5: `POST /v1/chat`

**Files:**
- Create: `apps/api/src/embr_api/services/chat.py`, `apps/api/src/embr_api/routes/chat.py`
- Modify:
  - `apps/api/src/embr_api/core/database.py`: add `get_session_factory(request)`.
  - `apps/api/src/embr_api/main.py`: build `app.state.chat_ai` in the lifespan, and include the router.
  - `packages/api-client/openapi.json` and `src/schema.d.ts`: regenerated.
  - `packages/api-client/src/index.ts`: export `ApiChatRequest`, `ApiChatTurn` and `ApiChatEvent` (the union of the eight event schemas).
- Test: `apps/api/tests/test_chat.py`

**Interfaces:**
- Consumes: Tasks 1 to 4, `find_about_you`, `save_signed_in_user`.
- Produces:
  - `run_chat(*, session_factory, ai: ChatAI, person: SignedInPerson, turns: list[ChatTurn], limit: int, trace: ChatTrace) -> AsyncIterator[ChatEvent]`. `ChatTrace` comes in Task 6. Until then, a do-nothing stand-in with the same methods is used.
  - Each database step opens its own short session (`async with session_factory()`), so no connection is held while Claude writes.
  - The route `POST /v1/chat`: `response_class=EventSourceResponse`, tag `chat`, 401 documented. It returns `AsyncIterator[ChatEvent]`.
  - Sign-in and the request's rules are checked before streaming starts, so they answer 401 and 422 as usual.
- **Steps in `run_chat`:**
  1. Save the person, then `count_and_record` and commit. Send `remaining`.
  2. If over the limit: send `fixed` `limit` with `retry_in_hours`, then `done`. Make no AI call.
  3. Load the person's saved answers.
  4. Run the check. If the category isn't `ordinary`, send its `fixed` reason (`medical_decision` maps to `medical`), then `done`. Never send a suggestion after a safety reply.
  5. Embed the newest message as a query, then search the top 5 with the person's preferences. If it isn't `close_enough`, send `fixed` `not_in_guides`, then the suggestion if any, then `done`.
  6. Stream the answer as `text` events. Then send `sources`: the pages cited, each once, in the order first cited (from `source` and `title` on `ChunkHit`). Then the suggestion if any, then `done`.
  7. If `AIUnavailable` happens anywhere: send `error` `ai_unavailable`, then `done`. The question still counts.
- **The suggestion** (only when the person has saved answers): the mentioned condition if it differs from the saved one, plus the mentioned joints and topics not already saved. If nothing is new, no event. The API never saves it: pull request 4's confirm card saves through `PUT /v1/me/about-you`.

- [ ] **Step 1: Write the failing tests.** Use the `client` fixture, with `get_chat_ai` overridden by fakes that record their calls. Two guide pages are saved with `FakeEmbedder` numbers. SSE bodies are read with a small `events(response)` helper in the test file.
  - `test_an_ordinary_question_streams_its_events_in_order`: exactly `remaining`, `text`, `text`, `sources`, `done`.
  - `test_sources_are_the_pages_cited_each_once_in_order`
  - `test_each_safety_category_gets_its_fixed_reply_and_no_search_or_answer` (parametrized over the four categories)
  - `test_a_question_far_from_every_page_gets_not_in_guides`
  - `test_the_31st_question_in_24_hours_gets_the_limit_without_any_ai`: 30 times inserted 1 hour ago; the events are `remaining(0)`, `fixed(limit, retry_in_hours=23)`, `done`; the checker isn't called, and there are still 30 rows.
  - `test_remaining_counts_down`
  - `test_two_questions_at_once_at_the_limit_answer_only_one` (Review Focus 1): `asyncio.gather` on `run_chat` at 29.
  - `test_the_check_failing_sends_an_error_and_still_counts`
  - `test_the_answer_failing_halfway_keeps_the_text_and_ends_with_done` (Review Focus 2)
  - `test_leaving_mid_answer_closes_the_claude_stream` (Review Focus 3): take two events, `aclose()` the generator, and the fake answerer has been closed.
  - `test_a_suggestion_lists_only_whats_new`: saved `oa` and `knees`, mentions `oa`, `knees` and `hips`; the suggestion is joints `["hips"]` and condition `None`.
  - `test_no_suggestion_without_saved_answers`
  - `test_the_persons_answers_reach_the_answer_and_the_search`
  - `test_chat_works_before_me_has_run`
  - `test_chat_needs_sign_in` (401)
  - `test_a_refused_request_never_repeats_the_message` (422)
  - `test_the_spec_lists_every_event`: `app.openapi()` has all eight event schemas.
- [ ] **Step 2: Run them and see them fail.** `uv run pytest tests/test_chat.py --no-cov`. Expected: FAIL, 404.
- [ ] **Step 3: Write the service and route.**
- [ ] **Step 4: Run them and see them pass.** Same command. Expected: PASS.
- [ ] **Step 5: Regenerate the client.** Repo root: `pnpm generate:api`. Expected: the spec gains `/v1/chat` and the event schemas. `check:api` passes once committed. Before that, regenerating twice gives identical files.
- [ ] **Step 6: One real question (optional, ask Ryan first).** If Ryan has put his Anthropic key in `apps/api/.env`, ask before sending one real question through Swagger UI at `/docs` (well under 1 cent). Check that text streams and sources appear. Skip it if he says no.
- [ ] **Step 7: Checkpoint.** Commit section: `added the chat route`.

---

### Task 6: Numbers-only traces in Langfuse

**Files:**
- Modify: `apps/api/pyproject.toml` and `uv.lock` (`uv add opentelemetry-sdk opentelemetry-exporter-otlp-proto-http`), `apps/api/src/embr_api/main.py` (the tracer in the lifespan, shut down at exit), `apps/api/src/embr_api/services/chat.py` and `routes/chat.py` (a real `ChatTrace` replaces the stand-in)
- Create: `apps/api/src/embr_api/chat/tracing.py`
- Test: `apps/api/tests/test_chat_tracing.py`

**Interfaces:**
- **`create_tracer_provider(settings) -> TracerProvider | None`:**
  - Gives `None` unless both the Langfuse secret key and the project ID are set.
  - Otherwise a `BatchSpanProcessor` with an `OTLPSpanExporter(endpoint=..., headers=...)` (the Global Constraints values).
  - Not set as OpenTelemetry's global provider.
- **`ChatTrace`** has one root span `chat`, with `langfuse.trace.name` `chat` and `langfuse.trace.metadata.outcome` (one of `answered`, `fixed:<reason>`, `error`).
- **Child spans:**
  - `check` and `answer`: `langfuse.observation.type` `generation`, `gen_ai.request.model`, and `langfuse.observation.usage_details` and `langfuse.observation.cost_details` as JSON numbers. `check` also carries `langfuse.observation.metadata.category`.
  - `search`: `langfuse.observation.metadata.embedding_tokens`, `.best_distance`, and `.chunk_ids` (comma-separated library chunk IDs; the library is public).
- **Flushing:** after `done` is yielded, `await asyncio.to_thread(provider.force_flush, 2000)`, which is the most it waits. Any exception there is swallowed and logged without content.

- [ ] **Step 1: Write the failing tests.** Use an `InMemorySpanExporter` with a `SimpleSpanProcessor`.
  - `test_one_trace_per_question_with_its_steps`: an answered question gives `chat`, `check`, `search` and `answer`.
  - `test_a_safety_reply_traces_only_the_check`
  - `test_traces_carry_numbers_only`: every attribute key is on an allow-list (the names above, plus OpenTelemetry's own), and no attribute value contains the message, any earlier turn, or the person's saved answers.
  - `test_cost_comes_from_haikus_prices`: 1,000,000 input and 1,000,000 output tokens give `{"total": 0.6}`.
  - `test_no_tracing_without_both_langfuse_settings`
  - `test_the_exporter_sends_langfuses_headers`
  - `test_langfuse_down_or_slow_never_stops_the_answer` (Review Focus 4): an exporter that raises and one that hangs both give a full event stream, and the hanging one adds at most about 2 seconds.
- [ ] **Step 2: Run them and see them fail.** `uv run pytest tests/test_chat_tracing.py --no-cov`. Expected: FAIL on import.
- [ ] **Step 3: Write `tracing.py` and wire it in.**
- [ ] **Step 4: Run them and see them pass,** then the whole API suite. Expected: PASS, coverage of at least 90%.
- [ ] **Step 5: Checkpoint.** Commit section: `added langfuse traces`.

---

### Task 7: The fake test page, Terraform and the docs

**Files:**
- Create: `apps/api/src/embr_api/chat/fake_library.py`
- Modify: `infra/secrets.tf`, `infra/run.tf`, `infra/variables.tf`, `infra/terraform.tfvars.example`, `docs/deploy.md` ("Ask Embr's keys"), `docs/testing.md`
- Test: `apps/api/tests/test_chat_fake_mode.py`

**Interfaces:**
- **`python -m embr_api.chat.fake_library`** (run from `apps/api`):
  - Refuses (exit 1, with a plain message) unless `EMBR_AI_MODE=fake`.
  - Otherwise saves or updates one page at `https://example.org/embr-test-guide`: title "Living with arthritis (test page)", source "Embr test page", one chunk with heading "Stiff hands in the morning" and text "Warm water, gentle hand exercises and a jar opener can make stiff hands easier in the morning.", embedded by `FakeEmbedder` (model `fake-embedder`).
  - Real search compares only `voyage-4` chunks, so the test page never shows up in real answers.
- **Terraform:**
  - A `for_each` over three new secret boxes: `embr-anthropic-api-key`, `embr-voyage-api-key` and `embr-langfuse-secret-key`. Each gets a placeholder version (ignore `enabled`, like Neon's) and read access for the API's service account.
  - New Cloud Run env vars from them: `EMBR_ANTHROPIC_API_KEY`, `EMBR_VOYAGE_API_KEY` and `EMBR_LANGFUSE_SECRET_KEY`.
  - `EMBR_LANGFUSE_PROJECT_ID` comes from a new variable `langfuse_project_id` (not secret, default `""`, which means tracing is off).
  - The existing Neon box is left untouched.
  - Memory stays at 512 MiB unless Step 4 says otherwise.

- [ ] **Step 1: Write the failing tests:**
  - `test_fake_mode_answers_from_the_test_page`: run the command, then the app with `ai_mode="fake"`. "What helps stiff hands?" streams "From the guides: …" and a `sources` event with the test page.
  - `test_fake_mode_gives_the_fixed_reply_for_dose_questions`
  - `test_the_test_page_command_refuses_outside_fake_mode`
- [ ] **Step 2: Run them and see them fail, write `fake_library.py`, then run them and see them pass.** `uv run pytest tests/test_chat_fake_mode.py --no-cov`.
- [ ] **Step 3: Write the Terraform.** Then run `terraform -chdir=infra fmt -check` and `terraform -chdir=infra validate`. Expected: both pass. Don't run `apply`: Ryan does that.
- [ ] **Step 4: Measure memory.** Build the API image, run it with `EMBR_AI_MODE=fake` against the local database, send one fake chat, then read `docker stats --no-stream`. If it uses more than about 350 MiB, set Cloud Run to 1 GiB in `run.tf` and say why.
- [ ] **Step 5: Write the docs.**
  - `docs/deploy.md` "Ask Embr's keys" covers:
    - Ryan's setup: the Anthropic Console ($5 credits, a monthly limit such as $10, an API key) and Langfuse Cloud (US region, project `embr`, its secret key and project ID).
    - `terraform apply`.
    - Adding each key in Secret Manager as a new version.
    - Putting the project ID in `terraform.tfvars`.
    - That Cloud Run picks up keys at the next cold start, or right away with a new revision.
    - Until the keys are in, the chat answers `ai_unavailable`, and nothing breaks.
  - `docs/testing.md`: every new test file, and the totals.
  - `apps/api/.env.example`: every new setting.
- [ ] **Step 6: Run every check.**
  - `pnpm check`, then `CI=1 pnpm test:e2e` (nothing in the web app changed, but the client did), then `pnpm build`.
  - Expected: everything passes.
  - Report plainly what passed and what failed.
- [ ] **Step 7: Checkpoint.**
  - Commit sections: `added the fake test page`, `added ask embr's keys to terraform`, and `added the chat api plan` for this file. `TODO.md` and `DONE.md` ride along.
  - Show Ryan every changed file, grouped by section, and wait for "make the commits".

### After merge

1. The deploy applies migration `0006` on Neon, and `POST /v1/chat` goes live. It answers `ai_unavailable` until the keys are in, and nothing calls it until pull request 4.
2. Ryan follows `docs/deploy.md` "Ask Embr's keys": `terraform apply`, then adds the three keys.
3. Ryan sends one question through the live API's `/docs` to check it works.
4. Then pull request 4: the Ask Embr page.

### For pull request 4 (noted here, not built now)

- **The page:** every state in the spec's chat table, built on these events.
- **The end-to-end test:** it runs the API with `EMBR_AI_MODE=fake` (Playwright's `webServer.env`) and runs the test-page command in global setup.
  - Locally, `reuseExistingServer` would reuse an API already running in real mode, so the test must make sure it isn't.
- **Message length:** JavaScript counts an emoji as 2 characters where Python counts 1. Checking the length in the browser therefore stops at or before the API's limit, which is safe.
- **The Profile card's empty text** becomes the spec's.
- **The Voyage sentence** goes in the notice until Ryan opts out.
- **Reading the stream:** a stream that ends without `done` (for example the database failing partway) counts as an error. Lines that start with `:` are keep-alive comments and are skipped.
- **The end-to-end question** must share words with the test page, or the fake embedder puts it past the 0.72 cut-off. "What helps stiff hands?" works (about 0.67).
