# Ask Embr, pull request 2: "about you" — build plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Signed-in people can save, see, change and delete a short "about you" (which arthritis, which joints, which topics) on their Profile page, stored in the API, ready for the chat (pull request 3) to personalize answers.

**Architecture:** A new `about_you` table (one row per person, deleted with them) behind `GET`, `PUT` and `DELETE /v1/me/about-you`, layered like check-ins (routes, services, repositories, models, schemas). The web app loads and saves it through the generated client and TanStack Query, and a new card on the Profile page shows every state. No AI in this pull request: the chat that fills it in comes in pull request 3.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy 2 async, Alembic, pytest + Testcontainers; Next.js, TanStack Query, Zod, Vitest + MSW, Playwright.

**Spec:** `docs/ai-informant-design.md`, the sections `"About you" (step 1)` and `The Profile page (new card, signed-in only)`. This plan adds the states the spec doesn't list (loading, load failed, saving, delete failed, an expired sign-in) and the empty state's wording while the chat isn't built yet; Ryan approves them with this plan.

## Global Constraints

- Ryan's git rules: no commits until Ryan has seen the changed files and says "make the commits". Each task ends with a checkpoint naming its commit section (lowercase, past tense, one line, no body, no AI attribution). Work on `feature/ask-embr-about-you`, never on `main`.
- Fixed lists only, never free text. The exact values (API and database) and the exact labels (screens):

  | Field | Value → label |
  | --- | --- |
  | `condition` (exactly one, required) | `ra` → "Rheumatoid arthritis (RA)", `oa` → "Osteoarthritis (OA)", `both` → "Both" (on the saved card: "Both RA and OA"), `other` → "Another kind", `not_sure` → "Not sure" |
  | `joints` (any number, 0 to 7) | `hands_wrists` → "Hands and wrists", `knees` → "Knees", `hips` → "Hips", `back_neck` → "Back and neck", `feet_ankles` → "Feet and ankles", `shoulders` → "Shoulders", `elbows` → "Elbows" |
  | `topics` (any number, 0 to 6) | `gadgets_tools` → "Gadgets and tools", `exercise_movement` → "Exercise and movement", `research_news` → "Research news", `sleep_energy` → "Sleep and energy", `work_travel` → "Work and travel", `mood_coping` → "Mood and coping" |

- Lists are always stored and sent back in the order of the table above, whatever order they were picked in.
- No diet topic (no diet advice).
- "About you" answers are health data: never in logs or error messages; a refused request (422) never repeats what was sent (the existing handler in `main.py` already does this; tests prove it for these routes).
- Signed-in only. There's no user ID in any address: the sign-in token decides whose answers these are.
- Existing gates hold: Ruff, strict mypy, pytest coverage ≥ 90%, ESLint, Vitest coverage, Playwright with WCAG 2.1 AA checks, `pnpm check:api` (regenerate the client in the same change as the API).
- Screens follow `docs/design.md`; invoke the frontend-design skill before writing the card. Big, easy-to-press buttons (sore hands): at least 56px tall, like the check-in's answers.

## Review Focus

1. **The same value twice** (`"joints": ["knees", "knees"]`): refused with 422, never saved twice. Test in Task 2.
2. **Someone else's answers:** a second person's `GET` never shows the first person's answers, and their `DELETE` never removes them. Test in Task 3.
3. **Saving before `/v1/me` has run** (the website calls `/v1/me` in the background, so a quick first save can arrive first): the save works and saves the person too, like check-ins. Test in Task 3.
4. **Two people on one browser:** after one signs out and another signs in, the card never shows the first person's answers (TanStack Query's memory is keyed by person and emptied when the person changes). Test in Task 4.
5. **A failed save keeps the picks:** when saving fails, the card stays open with the person's choices still picked, so they can press Save again without starting over. Test in Task 5.

---

### Task 0: Branch

- [ ] **Step 1:** From an up-to-date `main` (pull request #18 merged): `git switch -c feature/ask-embr-about-you`. This plan comes along uncommitted.

---

### Task 1: The `about_you` table

**Files:**
- Create: `apps/api/src/embr_api/models/about_you.py`, `apps/api/migrations/versions/0005_create_about_you_table.py`
- Modify: `apps/api/src/embr_api/models/__init__.py` (import it, like the others)
- Test: `apps/api/tests/test_about_you_table.py`

**Interfaces:**
- Produces: `CONDITIONS: tuple[str, ...]`, `JOINTS: tuple[str, ...]`, `TOPICS: tuple[str, ...]` (the values above, in that order) and model `AboutYou` in `models/about_you.py`.

`about_you`: `user_id` uuid **primary key** (`about_you_pkey`), FK → `users.id` on delete cascade (`about_you_user_id_fkey`); `condition` text not null, check `condition IN (...)` (`about_you_condition_check`); `joints` and `topics` text[] not null default `'{}'`, checks `joints <@ ARRAY[...]::text[]` (`about_you_joints_check`) and `topics <@ ARRAY[...]::text[]` (`about_you_topics_check`); `created_at`, `updated_at` timestamptz default `now()`. Using `user_id` as the key makes "one row per person" a rule of the database itself.

- [ ] **Step 1: Write the failing tests** (straight SQL with `run_sql`, like `test_check_ins_table.py`; each starts with `DELETE FROM users`):
  - `test_good_answers_are_saved` (condition `ra`, joints `{hands_wrists,knees}`, topics `{}`)
  - `test_one_row_per_person` (a second insert for the same person raises, naming `about_you_pkey`)
  - `test_condition_must_be_a_known_value` (`'lupus'` raises, naming `about_you_condition_check`)
  - `test_joints_and_topics_must_be_known_values` (parametrized: `{elbows,toes}` in joints, `{diet}` in topics; each raises, naming its check)
  - `test_answers_are_deleted_with_the_person`
- [ ] **Step 2: Run them and see them fail.** In `apps/api`: `uv run pytest tests/test_about_you_table.py --no-cov`. Expected: FAIL, `relation "about_you" does not exist`.
- [ ] **Step 3: Write the model and migration `0005`** by the `skills.md` recipe (`--rev-id 0005`), then fix the generated file by hand in migration 0003's style: explicit constraint names, a docstring explaining the table in plain words, `downgrade()` drops the table. Autogenerate may miss the array checks; write them by hand.
- [ ] **Step 4: Run them and see them pass.** `uv run pytest tests/test_about_you_table.py tests/test_database.py --no-cov`, then `uv run alembic check` against the local database. Expected: PASS, and "No new upgrade operations detected."
- [ ] **Step 5: Checkpoint.** Commit section: `added about you table`.

---

### Task 2: The rules for what can be saved

**Files:**
- Create: `apps/api/src/embr_api/schemas/about_you.py`
- Test: `apps/api/tests/test_about_you_rules.py`

**Interfaces:**
- Consumes: `CONDITIONS`, `JOINTS`, `TOPICS` from Task 1.
- Produces: `Condition`, `Joint`, `Topic` (`Literal` types of those values); `AboutYouAnswers(condition: Condition, joints: list[Joint], topics: list[Topic])` with `extra="forbid"` and strict types; `AboutYouResponse(AboutYouAnswers)` adding `updated_at: dt.datetime`, built from the model (`from_attributes=True`).

- [ ] **Step 1: Write the failing tests** (no database, like `test_check_in_rules.py`):
  - `test_good_answers_are_accepted`
  - `test_empty_joints_and_topics_are_allowed`
  - `test_condition_is_required`
  - `test_unknown_values_are_refused` (parametrized: condition `"lupus"`, joint `"toes"`, topic `"diet"`)
  - `test_the_same_value_twice_is_refused` (`["knees", "knees"]`) (Review Focus 1)
  - `test_wrong_types_are_refused` (joints `"knees"` as a string, condition `1`)
  - `test_nothing_extra_is_accepted` (a `user_id` field is refused)
  - `test_lists_come_back_in_the_fixed_order` (`["knees", "hands_wrists"]` becomes `["hands_wrists", "knees"]`)
- [ ] **Step 2: Run them and see them fail.** `uv run pytest tests/test_about_you_rules.py --no-cov`. Expected: FAIL on import.
- [ ] **Step 3: Write the schemas.** An `AfterValidator` on each list refuses repeats and sorts by the fixed order.
- [ ] **Step 4: Run them and see them pass.** Same command. Expected: PASS.
- [ ] **Step 5: Checkpoint.** Commit section: `added about you rules`.

---

### Task 3: The routes

**Files:**
- Create: `apps/api/src/embr_api/repositories/about_you.py`, `apps/api/src/embr_api/services/about_you.py`, `apps/api/src/embr_api/routes/about_you.py`
- Modify: `apps/api/src/embr_api/main.py` (include the router under `v1`), `packages/api-client/openapi.json` and `packages/api-client/src/schema.d.ts` (regenerated with `pnpm generate:api`), `packages/api-client/src/index.ts` (export `ApiAboutYou` and `ApiAboutYouAnswers`, like `ApiCheckIn`)
- Test: `apps/api/tests/test_about_you.py`

**Interfaces:**
- Consumes: Task 1's model, Task 2's schemas, `save_signed_in_user` and `find_user_id` from `repositories/users.py`.
- Produces:
  - repository: `find_about_you(session, *, user_id) -> AboutYou | None`, `save_about_you(session, *, user_id, answers: dict[str, Any]) -> AboutYou` (insert, or update on `about_you_pkey`, setting `updated_at = now()`), `delete_about_you(session, *, user_id) -> None`
  - service: `load_about_you(session, person) -> AboutYouResponse | None` (only reads: someone never saved has none), `save_about_you(session, person, answers) -> AboutYouResponse` (saves the person first, like `check_ins._user_id_of`), `delete_about_you(session, person) -> None` (safe to repeat; never saves someone new)
  - routes (router prefix `/me/about-you`, tag `about-you`, `401` documented):
    - `GET /v1/me/about-you` → 200, the answers, or `null` when none are saved
    - `PUT /v1/me/about-you` → 200, the saved answers (replaces any earlier ones)
    - `DELETE /v1/me/about-you` → 204

- [ ] **Step 1: Write the failing tests** (the `client` and `fake_clerk` fixtures from `conftest.py`):
  - `test_nothing_saved_answers_null`
  - `test_saving_answers_sends_them_back_in_order` (with `updated_at`)
  - `test_saving_again_replaces_the_answers`
  - `test_saved_answers_load_back`
  - `test_saving_works_before_me_has_run` (Review Focus 3)
  - `test_deleting_removes_the_answers_and_is_safe_to_repeat` (204 twice, then `GET` is `null`)
  - `test_deleting_never_saves_someone_new`
  - `test_people_only_see_and_delete_their_own_answers` (two people; Review Focus 2)
  - `test_every_route_needs_sign_in` (parametrized over the three; 401)
  - `test_a_refused_save_never_repeats_what_was_sent` (422; the response text doesn't contain the sent values)
- [ ] **Step 2: Run them and see them fail.** `uv run pytest tests/test_about_you.py --no-cov`. Expected: FAIL, 404 on every route.
- [ ] **Step 3: Write the repository, service and routes**, following `skills.md` "Add an API endpoint" and the check-in files.
- [ ] **Step 4: Run them and see them pass.** Same command. Expected: PASS.
- [ ] **Step 5: Regenerate the client.** Repo root: `pnpm generate:api`, then `pnpm check:api`. Expected: the spec and `schema.d.ts` gain the three routes; `check:api` passes.
- [ ] **Step 6: Run the API suite.** `pnpm --filter @embr/api test`. Expected: PASS, coverage ≥ 90%.
- [ ] **Step 7: Checkpoint.** Commit section: `added about you routes`.

---

### Task 4: The web app's data layer

**Files:**
- Create: `apps/web/src/lib/about-you.ts`, `apps/web/src/lib/about-you-api.ts`, `apps/web/src/lib/use-about-you.ts`
- Modify: `apps/web/src/test/server.ts` (default handlers: `GET` answers `null`, `PUT` sends back what was sent with an `updated_at`, `DELETE` 204)
- Test: `apps/web/src/lib/about-you.test.ts`, `apps/web/src/lib/about-you-api.test.ts`, `apps/web/src/lib/use-about-you.test.tsx`

**Interfaces:**
- Consumes: `ApiAboutYou`, `ApiAboutYouAnswers` (Task 3); `api`, `CheckInsError`, `problemOf`, `tokenFrom`, `Auth` (existing; `CheckInsError`'s name is historical: it covers any API call, and renaming it is out of scope).
- Produces:
  - `about-you.ts`: `CONDITIONS`, `JOINTS`, `TOPICS` (each `readonly { value, label }[]`, labels from Global Constraints), `type AboutYou = { condition, joints, topics }`, `aboutYouSchema` (Zod, the same rules as the API), `conditionLabel(value, { onCard }: { onCard: boolean })` ("Both" vs "Both RA and OA"), `labelsOf(values, list) -> string[]`
  - `about-you-api.ts`: `loadAboutYou(token) -> Promise<AboutYou | null>`, `saveAboutYou(token, answers: AboutYou) -> Promise<AboutYou>`, `deleteAboutYou(token) -> Promise<void>`; no answer becomes `CheckInsError("unreachable")`, a 401 `"signed-out"`, anything else `"server"` (the same `send`/`refused` pattern as `check-ins-api.ts`)
  - `use-about-you.ts`: `aboutYouKey(userId) = ["about-you", userId]`; `useAboutYou(): { status: "loading" } | { status: "failed"; problem; retry } | { status: "ready"; aboutYou: AboutYou | null }`; `useAboutYouActions(): { save(answers): Promise<void>; remove(): Promise<void> }`, each updating the remembered answers on success and throwing `CheckInsError` on failure

- [ ] **Step 1: Write the failing tests:**
  - `about-you.test.ts`: labels match the table; `conditionLabel("both", { onCard: true })` is "Both RA and OA"; the schema refuses unknown values and repeats.
  - `about-you-api.test.ts` (MSW): loads `null` and saved answers; saves and sends the right body with the token; deletes; no answer → `unreachable`; 401 → `signed-out`; 500 → `server`.
  - `use-about-you.test.tsx`: loading, then ready with `null`; ready with answers; failed with retry; `save` updates what `useAboutYou` returns without loading again; `remove` makes it `null`; **switching from one signed-in person to another never shows the first person's answers** (Review Focus 4).
- [ ] **Step 2: Run them and see them fail.** In `apps/web`: `pnpm exec vitest run src/lib/about-you*.test.ts src/lib/use-about-you.test.tsx`. Expected: FAIL on import.
- [ ] **Step 3: Write the three files.** Query options live beside the hook (or in `query-client.ts` next to `monthQuery`), using `tokenFrom(auth)`.
- [ ] **Step 4: Run them and see them pass.** Same command. Expected: PASS.
- [ ] **Step 5: Checkpoint.** Commit section: `added about you to the web app's data`.

---

### Task 5: The Profile card

**Files:**
- Create: `apps/web/src/components/account/about-you-card.tsx`, `apps/web/src/components/account/pick-any.tsx` (checkbox buttons with the same look as `AnswerOptions`; real checkboxes underneath, so keyboards and screen readers work)
- Modify: `apps/web/src/components/account/profile-screen.tsx` (the card sits under the account details, signed-in only; guests keep today's locked page)
- Test: `apps/web/src/components/account/about-you-card.test.tsx`, `apps/web/src/components/account/account-screens.test.tsx` (the Profile shows the card when signed in, never to guests)

**Interfaces:**
- Consumes: Task 4's `useAboutYou`, `useAboutYouActions`, lists and labels; `AnswerOptions` (for the one-choice condition); `Button`; `problemText`.

**Every state, with its exact wording** (new or changed wording is marked ✱; the rest is the spec's):

| State | When | What people see |
| --- | --- | --- |
| Loading ✱ | Answers still loading | The card's title, then a loading shape where the answers go (`LoadingOutline`), no text |
| Load failed ✱ | Loading failed | "Couldn't load this. Please try again." Button: "Try again". If the sign-in expired: "Your sign-in has expired. Sign in again to see this." (no button) |
| Empty ✱ | No answers saved | Title "What Ask Embr knows about you". "Nothing saved yet. Tell Ask Embr a little about your arthritis, so it can point you to what fits you." Button: "Add" |
| Adding / Changing | "Add" or "Change" tapped | Three questions with big buttons: "Which kind of arthritis do you have?" (pick one), "Which joints bother you most? Pick any.", "What would you like to hear about? Pick any." Buttons: "Save" and "Cancel". "Change" starts with the saved answers picked |
| No condition picked ✱ | "Save" tapped with no kind of arthritis picked | "Pick which kind of arthritis you have first." under the first question; nothing is sent |
| Saving ✱ | "Save" tapped | The Save button reads "Saving…" and can't be pressed again |
| Saved | Answers exist | Title "What Ask Embr knows about you". Three rows: "Arthritis" (for example "Both RA and OA"), "Joints" and "Topics" (labels joined with commas, or ✱ "None picked"). Buttons: "Change" and "Delete" |
| Just saved ✱ | Right after saving | The saved card, with "Saved." (announced to screen readers) |
| Save failed | The API refuses or is down | "Couldn't save that. Please try again." The questions stay open with the picks kept (Review Focus 5). If the sign-in expired ✱: "Your sign-in has expired. Sign in again to save this." |
| Delete, confirm | "Delete" tapped | "Delete what Ask Embr knows about you? It will ask again next time." Buttons: "Delete" and "Cancel" (focus starts on Cancel, like the check-in's delete) |
| Deleting ✱ | "Delete" confirmed | The Delete button reads "Deleting…" and can't be pressed again |
| Deleted | Done | "Deleted." then the empty state |
| Delete failed ✱ | The API refuses or is down | "Couldn't delete that. Please try again." The saved answers stay. If the sign-in expired: "Your sign-in has expired. Sign in again to delete this." |
| Guest | Not signed in | No card: the Profile page's existing locked page |

When pull request 3 brings the chat, the empty state's text becomes the spec's: "Nothing saved yet. Ask Embr will ask you a few quick questions the first time you open it." (noted in pull request 3's plan).

- [ ] **Step 1: Invoke the frontend-design skill** and read `docs/design.md`.
- [ ] **Step 2: Write the failing tests**, one per state in the table, with the exact wording, plus:
  - `it("keeps the picks when saving fails")` (Review Focus 5)
  - `it("sends nothing until a kind of arthritis is picked")`
  - `it("starts Change with the saved answers picked")`
  - `it("asks before deleting, and Cancel keeps the answers")`
  - `it("puts focus on Cancel when asking to delete")`
- [ ] **Step 3: Run them and see them fail.** `pnpm exec vitest run src/components/account`. Expected: FAIL.
- [ ] **Step 4: Write `pick-any.tsx`, `about-you-card.tsx`, and add the card to the Profile.**
- [ ] **Step 5: Run them and see them pass.** Same command. Expected: PASS.
- [ ] **Step 6: Look at it.** Run the app and the API locally, sign in, and take screenshots of the Profile at 390px and 1280px wide in the empty, changing, saved and delete-confirm states. Check the buttons fit and nothing wraps badly. Show Ryan.
- [ ] **Step 7: Checkpoint.** Commit section: `added the about you card to profile`.

---

### Task 6: End to end, docs and every check

**Files:**
- Create: `apps/web/e2e/about-you.spec.ts`
- Modify: `apps/web/e2e/accessibility.spec.ts` (if the signed-in Profile is checked there; otherwise the new spec checks it), `docs/testing.md` (every new test file, and the totals)

- [ ] **Step 1: Write the end-to-end test** with the Clerk test account and the real API: Profile shows the empty card; Add, pick "Osteoarthritis (OA)", "Knees", "Exercise and movement", Save; the saved card shows them and they survive a reload; Change to add "Hips", Save; Delete, confirm, and the empty card is back. Each state (empty, changing, saved, delete confirm) meets WCAG 2.1 AA. The test deletes the answers at the start, so it's safe to repeat.
- [ ] **Step 2: Run it.** Repo root: `pnpm test:e2e -- about-you`. Expected: PASS.
- [ ] **Step 3: Update `docs/testing.md`.**
- [ ] **Step 4: Run every check.** `pnpm check`, then `CI=1 pnpm test:e2e` (the production build, like CI and Vercel), then `pnpm build`. Expected: everything passes. Report plainly what passed and what failed.
- [ ] **Step 5: Checkpoint.** Commit sections: `added the about you end to end test`, plus `added the about you plan` for this file. `TODO.md` and `DONE.md` changes ride along. Show Ryan every changed file, grouped by section, and wait for "make the commits".

### After merge

The deploy applies migration `0005` on Neon automatically. Nothing else to do: the card works on the live site straight away for signed-in people.
