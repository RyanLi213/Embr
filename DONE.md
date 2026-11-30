# Done

Finished tasks, newest first.

- 2026-11-29: Lowered Clerk's minimum password length from 15 to 8 characters (Clerk's lowest allowed minimum; Ryan wanted 6), so signing up is easier; the leaked-password check stays on, at sign-up and sign-in
- 2026-11-29: The READMEs, docs and to-do lists brought up to date after #9, merged in PR #10 (also the first real test of Vercel's Deployment Checks: the website was held about 3.5 minutes and went live one second after the API deploy passed)
- 2026-11-29: `fix/website-waits-for-api`, merged in PR #9 (the deploy workflow's first step posts `Vercel - embr: api-deployed` on each commit, pending and then success or failure; Vercel's Deployment Checks wait for it, so after a merge the website only goes live once the new API is live and `/v1/health/ready` answers 200; the check was added in Vercel the same day)
- 2026-11-29: `fix/errors-and-health`, merged in PR #8 (errors say what really went wrong: Embr unreachable, something on our side, or an expired sign-in, with a Sign in button; grey loading shapes instead of blank areas; retries only when they can help; one back button on today's check-in; `/v1/health` split into `/v1/health/live` and `/v1/health/ready`, which answers 503 when the database is down; a Google Cloud uptime check on `/ready` every 15 minutes that emails Ryan, switched on with `terraform apply`; 488 tests)
- 2026-11-29: Milestone 2 part 6, `feature/sync-check-ins`, merged in PR #7 (signed-in check-ins saved to the account: a `check_ins` table and `PUT`, `GET`, `POST /import` and `DELETE` routes under `/v1/check-ins`; the website loads one month per request with TanStack Query and empties it at sign-out; change or delete any day with an Undo for 10 seconds; missed days from the last 7 added from the calendar; browser check-ins move in at sign-in, asking which to keep when a day differs; the check-in page reads its address inside `<Suspense>` so the production build works; 470 tests; the deploy added the table to Neon)
- 2026-11-27: Milestone 2 part 5, `feature/api-online`, merged in PR #6 (the API online on Google Cloud Run in `us-east4`, set up with Terraform in `infra/`; Neon Postgres 18, its address kept in Secret Manager; keyless deploys from GitHub Actions that run migrations first and check `/v1/health` after, and the first automatic run passed; the live site points at the API, so signing in there saves the person in Neon; `docs/deploy.md` and a Terraform check in CI)
- 2026-11-23: Milestone 2 part 4, `feature/sign-in` (sign-in and sign-up with Clerk in the Figma layout; our own `users` table with email, name and phone; the API checks Clerk's token and `GET /v1/me` saves each person; Profile with sign out, Community "coming soon" once signed in, name in the sidebar; saving works on the laptop until the API is online; 238 tests including a signed-in end-to-end test)
- 2026-11-22: Put the web app online: Vercel project `embr` now deploys `apps/web` (Next.js) at https://embr-lovat.vercel.app instead of the website; the API stays on the laptop for now
- 2026-11-22: Milestone 2 part 3, `feature/calendar` (month calendar coloured from each day's check-in; tapping a day shows its answers and note; earlier months; colour key shared with home; 36 new unit tests and 2 end-to-end tests)
- 2026-11-22: Milestone 2 part 2, `feature/guest-check-in` (check-in flow saved in the browser with the "Embr's glow" answers, flare question and note; today's answers with "Change answers"; home "done" card and coloured week strip; 125 web unit tests and a full check-in end-to-end test)
- 2026-11-22: Fix CI end-to-end tests: save a failure report, test a production build (no more flaky test), show real file and line for crashes, merged in PR #2
- 2026-11-20: Milestone 2 part 1, `feature/home-screen` (theme, logo, mascot, landscape, app shell, welcome and home screens, locked pages, tests, `pnpm check` and the testing guide), merged in PR #1
- 2026-11-14: Milestone 1, walking skeleton (web app, API, database, tests, CI)
- 2026-11-13: Create the `.env` file (`apps/api/.env`, with a committed `.env.example`)
- 2026-11-13: Update the README
- 2026-11-13: Track the to-do and done lists on GitHub
- 2026-11-13: Decided the tech stack
- 2026-11-12: Gitignore the env and agent files (`.env`, `AGENTS.md`, `CLAUDE.md`, `TODO.md`, `DONE.md`)
