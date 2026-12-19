# Testing Embr

How Embr is checked before any change reaches `main`: what each check and test is, why it exists, and how to run it. Written for anyone working on the code, including people new to automated testing.

- [Quick start: `pnpm check`](#quick-start-pnpm-check)
- [The checks at a glance](#the-checks-at-a-glance)
- [Each check explained](#each-check-explained)
- [Every test, and what it protects](#every-test-and-what-it-protects)
- [Why this mix of tests](#why-this-mix-of-tests)
- [What CI runs](#what-ci-runs)
- [Writing a new test](#writing-a-new-test)
- [When something fails](#when-something-fails)
- [Further reading](#further-reading)

---

## Quick start: `pnpm check`

Open Docker Desktop, then run from the repo root:

```
pnpm check
```

This runs **every check that CI runs, in the same order**, and stops at the first failure. One gap: on your computer the end-to-end tests use the dev server, which never builds pages ahead of time, so a broken production build can still pass here (the check-in page once did). For changes in `apps/web`, also run `CI=1 pnpm test:e2e`, which tests a production build the way CI and Vercel do.

### What `pnpm check` does

It is a script in the root `package.json`. It chains eight commands with `&&`, which means "run the next one only if the last one passed":

| Step | Command | What it checks | Time |
| --- | --- | --- | --- |
| 1 | `pnpm lint` | Code style and common mistakes, without running anything | seconds |
| 2 | `pnpm typecheck` | Every piece of code gets the kind of data it expects | seconds |
| 3 | `pnpm check:api` | The web app's copy of the API description is up to date | seconds |
| 4 | `pnpm --filter @embr/api test` | API tests, including a real throwaway database; coverage 90% minimum | under a minute |
| 5 | `pnpm --filter @embr/web test:coverage` | Web unit tests; coverage 90% minimum | under 30 s |
| 6 | `pnpm db:up` | Starts the local database in Docker (needed by step 8) | seconds |
| 7 | `pnpm db:migrate` | Brings the database's tables up to date | seconds |
| 8 | `pnpm test:e2e` | A real browser clicks through the real app, and every page is checked for accessibility. Needs Clerk's keys: `apps/web/.env.local` on your laptop, the repo's Actions secrets in CI | about 1 min |

**Why fastest first:** a typo found by lint in 5 seconds should not wait behind a minute of browser tests. **Why stop at the first failure:** once something is broken, the later results are not worth waiting for. Fix it and run again.

**Why the same order as CI:** the GitHub workflow (`.github/workflows/ci.yml`) runs these same steps. One command that matches CI means "it works on my machine" and "it works in CI" are the same claim. If you add or change a step in one, change the other too.

**Turbo remembers:** steps 1, 2 and the tests inside them are run through Turborepo. If no file changed since the last run, Turbo replays the saved result in milliseconds (`FULL TURBO`).

---

## The checks at a glance

| Check | Tool | Catches | Runs the code? | Where the files are |
| --- | --- | --- | --- | --- |
| Lint | ESLint (web), Ruff (API) | Mistakes and bad habits: unused imports, misused React hooks, formatting | No | Config: `apps/web/eslint.config.mjs`, `apps/api/pyproject.toml` |
| Type check | TypeScript (web, api-client), mypy (API) | Pieces that don't fit, such as text passed where a number is needed | No | Config: `tsconfig.json` files, `apps/api/pyproject.toml` |
| API contract | `openapi-typescript` + `git diff` | The API changed but the web app's typed client was not regenerated | No | `packages/api-client/` |
| Unit tests | Vitest (web), pytest (API) | One small piece giving a wrong answer | Yes, in isolation | Next to the code: `*.test.ts(x)`; `apps/api/tests/` |
| Integration tests | pytest + Testcontainers | Pieces that each work alone but fail together (API + real database) | Yes, several real pieces | `apps/api/tests/test_database.py` |
| End-to-end tests | Playwright + Chromium | The whole app failing a real user journey | Yes, everything | `apps/web/e2e/` |
| Accessibility | axe (inside Playwright) | Pages that break the WCAG 2.1 AA rules: contrast, labels, headings | Yes, real pages | `apps/web/e2e/accessibility.spec.ts` |
| Coverage | Vitest (v8), pytest-cov | Code that no test ever ran | Measures the tests | Thresholds: `apps/web/vitest.config.mts`, `apps/api/pyproject.toml` |

---

## Each check explained

### Lint

**What:** reads every file and flags code that is legal but likely wrong or messy. Think of a spell-checker and grammar-checker for code. Nothing runs, so it is the fastest check.

**Why it matters:** it catches whole families of bugs for free, such as a React hook called inside an `if`, which breaks in confusing ways at runtime. It also keeps the code looking the same no matter who wrote it.

**Run alone:** `pnpm lint`. A failure prints the file, the line, and the rule's name, for example `src/proxy.ts 12:5 error 'x' is defined but never used`.

### Type check

**What:** TypeScript and mypy check that every function gets the type of data it expects, before anything runs.

**Example from Embr:** `useCurrentHour()` returns `number | null` (a number in the browser, `null` on the server, which can't know the visitor's time). `greetingFor()` only accepts a number. Writing `greetingFor(hour)` without handling `null` fails the type check:

```
Argument of type 'number | null' is not assignable to parameter of type 'number'.
```

That forced the safe version, `hour === null ? "Hello" : greetingFor(hour)`. Without the type check this would have been a crash that only happened on the server, only sometimes: the hardest kind of bug to find.

**Run alone:** `pnpm typecheck`. In the web app it first runs `next typegen`, which also catches links to pages that don't exist.

### API contract check

**What:** the web app never calls the API by hand-written URLs. It uses a typed client generated from the API's OpenAPI description (`packages/api-client`). This check regenerates that client and fails if the result differs from the committed copy.

**Why it matters:** it guarantees the web app and the API agree on every endpoint and every field. If someone renames a field in the API and forgets the client, this fails instead of the live app.

**Run alone:** `pnpm check:api`. If it fails, run `pnpm generate:api` and commit the regenerated files with the API change.

### Unit tests

**What:** test one small piece on its own, with fixed inputs, and check the answer. They are fast enough to run hundreds of times a day.

- **Web (Vitest):** run in **jsdom**, a pretend browser written in JavaScript. It builds the page's structure so a test can find and click things, but draws nothing, so it is very fast. Test files sit next to the code they test and end in `.test.ts` or `.test.tsx`. Vitest finds them with the pattern `src/**/*.test.{ts,tsx}` in `apps/web/vitest.config.mts`.
- **API (pytest):** test files are in `apps/api/tests/` and start with `test_`.

**Run alone:** `pnpm --filter @embr/web test` (web) or `pnpm --filter @embr/api test` (API). To run one web file: `pnpm --filter @embr/web test today` runs only files whose name contains "today".

### Integration tests

**What:** check that several real pieces work together. `apps/api/tests/test_database.py` uses **Testcontainers** to start a brand-new Postgres in Docker, applies every migration, checks the API against it, and throws it away afterwards.

**Why it matters:** a fake database can't catch a broken migration or a query Postgres rejects. A real throwaway one can, and because it is new every time, tests never depend on leftover data.

The web test `api-status.test.tsx` sits between unit and integration: it uses the real API client and the real `fetch`, and only the network is faked (with MSW).

### End-to-end tests

**What:** Playwright starts the API and the web app, opens a real **Chromium** (the browser engine inside Google Chrome) without a window, and clicks through the app like a user.

**Why it matters:** this is the only check that proves the pieces work together in a real browser, for example that a first-time visitor really lands on the welcome page and that "Check in now" really works. It is also the only place the screens in `src/app/` are tested, because unit coverage leaves them out on purpose.

**Run alone:** `pnpm db:up`, then `pnpm test:e2e`. **Stop the API first** if it's running: the tests start their own, with Ask Embr's fake AI (`EMBR_AI_MODE=fake`), so they never make paid calls, and Playwright stops with a message if port 8000 is taken. Global setup saves the fake AI's test page in the database. To run one file: `pnpm --filter @embr/web test:e2e first-visit`. The first run is slower because the web app compiles each page on its first visit.

### Accessibility checks

**What:** inside the end-to-end tests, **axe** checks every page against the WCAG 2.1 AA rules: colour contrast, every button and link having a name, sensible headings, and more. Each page is checked at computer and phone size, because the layout changes.

**Why it matters for Embr:** many people with arthritis are older or have trouble with fine movements, and some use screen readers or zoom. These checks have already caught two real problems: a logo whose spoken name didn't match its visible text, and a menu link read aloud with a missing space.

### Coverage

**What:** measures how much of the code the unit tests actually ran. CI fails if it drops below **90%** for the web app or the API.

| Column | Counts |
| --- | --- |
| % Stmts | instructions that ran |
| % Branch | at every decision (`if`, `? :`), whether tests tried **every path** |
| % Funcs | functions called at least once |
| % Lines | lines that ran |
| Uncovered Line #s | the exact lines no test ran: where a test is missing |

**Branch is the most telling column.** You can run every line and still never test the "else" case.

**Coverage shows code ran, not that it is right.** A test with no `expect(...)` still counts. That is why every test must check a real result.

**Left out on purpose:** `src/app/**` (screens, tested end-to-end), `src/components/ui/**` (shadcn components, tested by their authors; our own change to `button.tsx` has its test) and the tests themselves.

---

## Every test, and what it protects

**1,280 tests in total**: 557 web unit, 681 API, 42 end-to-end.

Web unit tests never contact Clerk or the API: `src/test/clerk.tsx` is a fake Clerk that starts every test signed out, and `signInAs()` signs in a made-up person (`signInAs({ id })` for a second person on the same browser). `src/test/server.ts` is a fake API (MSW) with default answers for every route. `src/test/render.tsx` renders a screen inside the app's memory of loaded data (TanStack Query) and the Undo bar, fresh for each test. `src/test/navigation.ts` stands in for Next.js's address reader (`useSearchParams`), for screens that keep something in the address, like the calendar's month; `visit()` puts the test browser on an address.

### Web unit tests (Vitest), `apps/web/src/`

| File | Tests | Protects |
| --- | --- | --- |
| `lib/today.test.ts` | 13 | Greeting changes at the right hours (4:59 am, 5:00, 11:59, 12:00, 4:59 pm, 5:00 pm); the date reads "Wednesday, November 18"; dates use local time, not UTC (so an evening check-in isn't saved as tomorrow); the week runs Monday to Sunday, including Sundays and weeks that cross a month |
| `lib/utils.test.ts` | 2 | The `cn` helper joins class names and lets a later Tailwind class win |
| `components/ui/button.test.tsx` | 2 | Links styled as buttons keep only one of two clashing classes: a large button's own text size and weight, not the base's, and a link's own classes (like wrapping onto two lines) over the button's |
| `lib/check-in.test.ts` | 34 | **Day colour:** a typical day, the best, middle and worst answers, flare always wins, each answer counts the right way (pain and stiffness flipped, energy not), overall counts 1.5 times, and the closest scores either side of 3.5 and 2.5. **Rules (Zod):** answers must be whole numbers from 1 to 5, nothing missing, flare is yes or no, the note is 240 characters at most and trimmed, the date is a real YYYY-MM-DD day |
| `lib/check-in-questions.test.ts` | 11 | The five questions come in order with five answers each; each saved number shows the right words; the one-line summary ("Pain was a whisper and your mood felt light.") at both ends of each scale and on a flare day |
| `lib/store-load-check-in.test.ts` | 18 | Check-ins are saved by day, one per day, without losing other days; rule-breaking check-ins are refused; damaged or unreadable saved data is skipped instead of crashing; a browser that blocks storage is handled; listeners hear saves, including from another tab; deleting days keeps the rest and leaves nothing behind once all are gone |
| `lib/calendar.test.ts` | 45 | Months count from 1; moving between months, including across a new year and back more than a year; "November 2026"; a month starting on Sunday gets 6 empty squares and one starting on Monday none; 28, 29 (leap year) and 31-day months; a saved date in words; past, today and future; what a screen reader hears for each kind of day; a month's and a year's first and last day (for loading them); counting days across months and years; counting check-ins in each month; a missed day can be added up to 7 days back; the day asked for in the address is used only when it's a real day up to today. **The month in the calendar's address:** a past month, one years back and this month open; anything else (missing, empty, `2026-13`, `2026-00`, a month still to come, `2026-3`, a whole day, a two-digit year, words) means this month; this month's address is plain `/calendar` |
| `components/calendar/calendar-view.test.tsx` | 34 | Opens on this month with today picked; each day's colour from its check-in, read out for screen readers; the heading for good, okay, hard and flare days; a tapped day shows its answers and note, with Change answers and Delete; the details scroll into view on phones; today's check-in can be changed, or "Check in now" is offered; an empty day in the last 7 days offers a check-in ("Check in for this day") and says why, an older one says it's too long ago; deleting asks first (focus on Cancel), and Undo puts it back; Cancel keeps it; future days can't be picked; back a month and forward again (the picked day is cleared), never past this month. **The month in the address:** it changes with the month without adding steps to the browser's history; the calendar opens on the address's month; a month it can't show falls back to this month and is tidied out of the address. **The month picker:** a picked month shows (the picked day is cleared), and This month comes back. **At midnight into a new month:** the calendar moves to the new month and year, with the old one a step back; a month asked for in the address stays; a day tapped in the old month is forgotten. Signed in, the account's check-ins show (not the browser's), the month before is loaded ahead, and a failed load says so and tries again; a month that fails to load keeps the month's name and arrows working; grey squares sit under the new month's name while it loads, never days that look empty; a month picked from a loaded year shows without loading again; nothing shows on the server; it says which problem stopped the load (Embr unreachable, or something on our side), asks to sign in again when the sign-in has expired, and says so when deleting fails; the calendar's grey shapes show while waiting |
| `components/calendar/month-picker.test.tsx` | 12 | The month's name says it opens a choice of months; the panel opens on the year on screen, with that month marked and focused; each month shows how many days were checked in (nothing for none), and is named for screen readers and voice control with its shown words first, then the full month in brackets ("Mar (March), 2 check-ins, 2026"; "1 check-in" for one); picking a month shows it and closes; months still to come and next year can't be picked; back a year with that year's numbers, and forward again; no limit going back; This month in one tap, off while on this month; Escape closes it, puts focus back on the month's name, and it opens again at the month on screen. Signed in, the year's numbers load only once opened, in one request, and when they can't load it says so and months can still be picked |
| `lib/start-watch.test.tsx` | 6 | Whether Clerk (our sign-in service) starts: nothing is said when it does, or before 8 seconds; after that, whether this browser blocks storage or sign-in couldn't start; it goes away if Clerk starts late, and the wait starts over if Clerk has to |
| `lib/move-later.test.ts` | 3 | "Not now" on "Move your check-ins into your account?": remembered for the sign-in that tapped it, nothing when nobody has, and no crash when the browser blocks storage |
| `lib/use-check-ins.test.tsx` | 21 | Where check-ins come from: a guest's from the browser (the API is never asked); nothing while Clerk starts, and a problem if it never does (gone if it starts late); a signed-in person's from their account, one request per month with Clerk's token, never the browser's; a loaded month isn't asked for again; a failed load says so and tries again; a month that has loaded stays when reloading it fails; no token counts as failed; a newly asked-for month counts as loading instead of showing the last month's days; the month ahead is loaded for signed-in people only. **The month picker's numbers:** a guest's days counted per month from the browser, only that year's; nothing loads while the picker is closed; a signed-in person's whole year in one request; each month of that year is remembered, but a month already loaded is never replaced; a failed year says so, but a year that has loaded stays when reloading it fails. The browser's own check-ins: update straight after a save, the same object while nothing changes (React needs this), blocked storage, nothing on the server |
| `lib/check-ins-api.test.ts` | 12 | The website and API agree: loading asks for the whole month (even February in a leap year) with Clerk's token; saving sends the answers to that day's address with `questions_version`; deleting; importing sends each day and gives back what moved and what differed, in parts above the API's limit of 1,000, and sends nothing when there's nothing; every call fails loudly on 401, 422 or 500, or with no network; each failure is named: an expired sign-in (401), something on our side (404, 422, 500), or no answer at all |
| `lib/problems.test.ts` | 7 | What went wrong, in the person's words: no answer, an error on our side, an expired sign-in, a browser that won't save, or Embr not starting (this browser blocks storage, or our sign-in service didn't start); only no answer and server errors are worth trying again by themselves |
| `lib/query-client.test.ts` | 5 | A month that failed to load is tried twice more only when that can help (no answer, a server error), so a refused request shows its message straight away; no Clerk token counts as an expired sign-in |
| `lib/use-check-in-actions.test.tsx` | 8 | Saving and deleting: a guest's in the browser; signed in, in the account, updating the loaded month straight away (a month not loaded yet is left to load fresh), and the loaded year too, so the month picker's numbers stay right; a failed save changes nothing; what the API sends back is what's kept; a browser that won't save is named as a browser problem |
| `components/check-in/check-in-flow.test.tsx` | 15 | Nothing is picked at first and Continue is off; picking turns it on; focus moves to each new question for screen readers; Back keeps answers; the flare question and note come after the five; finishing saves every answer; the note stops at 240; a failed save explains and keeps the answers; changing answers starts from the saved ones; Back from the first question; signed in, it saves to the account (not the browser) with `questions_version`, shows "Saving…" and can't be tapped twice, and a failed save keeps the answers to try again; a past day says which day it's for, and Back goes to the calendar on that day's month; a failed save says whether Embr couldn't be reached or the problem is on our side |
| `components/check-in/check-in-screen.test.tsx` | 34 | No check-in today starts the flow (yesterday's doesn't count); finishing shows the thank-you; an existing check-in shows today's answers and can be changed; coming back after finishing shows the answers, not the thank-you again (a bug the end-to-end test found); changing answers offers an Undo that puts the old ones back; deleting starts a new check-in; a past day (from the calendar) shows that day, opens straight into changing when asked, can be checked in within 7 days, and is too long ago after that; every way back from a past day (Back, Back to calendar after changing its answers, and from "too long ago") goes to the calendar on that day's month, even months back, and a past day's answers have only the Back link, no second "Back to calendar"; a future or made-up day counts as today; signed in, today comes from the account, and a failed load says so, but a failed reload in the background keeps the answers; nothing shows on the server; the card's grey shapes show while waiting, and a message if Clerk never starts. **When the clock passes midnight:** a half-done check-in keeps its answers, says which day it's for and saves to that day, even for 7 days ago, on the last night of the month, and after leaving and coming back; changed answers save to their own day, and Undo puts that day back; "Start today's check-in instead" starts the new day with nothing picked, and focus on its question; with nothing answered, or today's answers on screen, the page moves on to the new day; a thank-you doesn't change; a day finished, or checked in somewhere else meanwhile, is let go of |
| `components/home/today-card.test.tsx` | 6 | The card invites a check-in, or shows today as done with its summary; it says so if Clerk never starts; it stays hidden on the server instead of flashing the wrong card; signed in, today comes from the account, and a failed load says so and tries again; grey shapes while loading, and a failed load says what went wrong |
| `proxy.test.ts` | 6 | A first-time visitor opening home is sent to `/welcome`; a welcomed visitor sees home; so does someone signed in, even in a browser never welcomed; other pages are never redirected; the proxy runs on every page (so Clerk knows who is signed in) but skips images and Next.js's own files |
| `components/api-status.test.tsx` | 5 | The status message (from `/v1/health/ready`) for loading, connected, database down (a 503 answer), API unreachable, and API error |
| `components/home/greeting.test.tsx` | 3 | Greets by time of day with today's date; changes when the hour turns without a reload; starts hidden on the server, which can't know the visitor's time |
| `components/home/week-strip.test.tsx` | 3 | Shows this week from Monday with today marked and described for screen readers; colours each day by its check-in (good, flare, hard); shows plain dots on the server |
| `components/brand/brand.test.tsx` | 4 | The logo links home and is read as "embr"; the decorative mascot is hidden from screen readers; the mascot keeps its shape; the landscape is hidden from screen readers |
| `components/shell/app-nav.test.tsx` | 10 | Which menu item counts as current; the sidebar links to every page and marks the current one; Ask Embr and Community are read as needing an account; the guest card; once signed in, the card shows the person (or their email) and Community unlocks; nothing flashes while Clerk starts; the phone menu marks the current page; on the phone's six-item bar Ask Embr shows the short word "Ask" but is named "Ask Embr" for screen readers and voice control |
| `lib/use-account.test.ts` | 8 | Loading, guest or signed in; the person's name, email, phone and initial (from the email, or "?", when there's no name); the API is only called where it can be reached: always on the laptop, from the live site only once its address is set |
| `components/account/save-account.test.tsx` | 5 | After sign-in the app tells our API who signed in (`GET /v1/me`) with Clerk's token; once per sign-in, not on every page; nothing for guests or without a token; the app keeps working when the API can't be reached |
| `components/account/account-screens.test.tsx` | 22 | If Clerk never starts, Profile, Community and Ask Embr show grey shapes and then say so, and the banner says nothing. Profile: guests are invited to sign in (and never see what Ask Embr knows); signed in it shows name, email and phone, leaves out missing details, shows the "What Ask Embr knows about you" card under the account, and signs out; Community: locked for guests, "coming soon" once signed in; the banner says signed-in check-ins are in the account; signed in with check-ins still in the browser, it asks to move them, and "Not now" waits until the next sign-in; the move card is only for signed-in people with browser check-ins; the phone avatar and home's Community link change once signed in; screens wait for Clerk instead of flashing the wrong page |
| `components/account/about-you-card.test.tsx` | 20 | The Profile's "What Ask Embr knows about you" card, with the exact wording of every state: the title and grey shapes while loading; a failed load says so and Try again loads again, an expired sign-in says to sign in again (no button); nothing saved invites Add; Add asks the three questions (one kind of arthritis; any joints; any topics); Save with no kind picked sends nothing and says to pick one first; saving shows "Saving…" and can't be tapped twice, then the saved rows ("Both RA and OA", labels joined with commas, "None picked") with "Saved.", which goes once Delete is tapped; Change starts with the saved picks, saves a pick taken away, and Cancel changes nothing; a failed save keeps the picks; deleting asks first (focus on Cancel), Cancel keeps the answers, "Deleting…" can't be tapped twice, then "Deleted." and Add again; a failed delete keeps the answers and says why |
| `lib/about-you.test.ts` | 14 | The "about you" lists and their words (kinds of arthritis, joints, topics); "Both" is spelled out as "Both RA and OA" on the card; labels come in the lists' order; the rules (Zod) match the API's: only listed values, each picked once, joints and topics may be empty, picks put in the lists' order |
| `lib/about-you-api.test.ts` | 9 | The website and API agree on `/v1/me/about-you`: loading gives null or the saved answers, saving sends the answers with Clerk's token and gives back what was saved, deleting; each failure is named (expired sign-in, our side, no answer) |
| `lib/use-about-you.test.tsx` | 11 | Loading while Clerk starts; a guest has nothing and the API isn't asked; loading, then nothing saved or the saved answers; a failed load says why and Try again loads again; remembered under the person's own ID, so **someone signing in next on the same browser never sees the last person's answers**; saving and deleting update every screen without loading again; a failed save or delete throws its problem and keeps what was there |
| `lib/news-api.test.ts` | 2 | The website and API agree on `/v1/news/for-you`: the picks come back, asked for with Clerk's token; a refusal throws |
| `lib/use-news-for-you.test.tsx` | 3 | The picks load (loading, then ready), say "failed" when they can't, and are remembered under the person's own ID |
| `lib/chat.test.ts` | 30 | Ask Embr's rules and words: the exact fixed replies (not in the guides, medical, emergency, crisis, off topic, and the limit with "about 1 hour" or "about 5 hours"); each problem's words; **the conversation sent: questions as the person's, answers and fixed replies as Ask Embr's, suggestions and problems left out, at most the last 10 turns, always starting with the person's**; the greeting by first name ("there" without one) and kind of arthritis; three questions to start with (the first joint's, the first topic's, then general ones, never twice); the confirm and "remember this?" lines; a suggestion added to what's saved, in the lists' order; "{n} questions left today" only at 5 or fewer; 1,000 characters allowed, 1,001 not, with emoji counted as 2 so the box stops at or before the API's limit |
| `lib/chat-api.test.ts` | 15 | Reading the streamed reply: events in one piece or split across pieces (even inside a character), keep-alive comments skipped, Windows line endings, data lines joined; the conversation is sent with Clerk's token and each event comes in order; **a reply that stops before `done`, breaks off partway, or sends something that isn't an event counts as cut off**; an expired sign-in, our side (422, 500) and no answer are each named |
| `lib/use-ask-embr.test.tsx` | 15 | The conversation: the question shows, "thinking" until the first words, then the answer grows piece by piece, with its sources and a suggestion; questions left follow the API; fixed replies and the limit; each new question sends the conversation so far; **asking twice before the reply sends one request**; **a half-written answer is removed when the AI fails or the reply is cut off**, and Try again asks once more without showing the question twice; each problem is named, offline included; **New chat and leaving the page stop the reply quietly**; screen readers hear the whole reply once, never each piece |
| `components/ask/ask-screen.test.tsx` | 6 | The `/ask` page: grey shapes while Clerk starts; locked for guests with the exact words; grey shapes while "about you" loads; a failed load says so and Try again works; an expired sign-in is told to sign in again (no button); the chat opens once it knows |
| `components/ask/first-visit.test.tsx` | 6 | The three first-visit questions, with the exact words: five kinds of arthritis plus "Skip for now"; focus moves to each new question; the confirm line ("Both RA and OA", empty parts left out) and Save sends the picks; Change goes back with the picks kept; a failed save keeps Save and says why; an expired sign-in is told to sign in again; skipping saves nothing |
| `components/ask/message-box.test.tsx` | 10 | The box: Send asks and empties it; Enter sends, Shift+Enter makes a new line, and Enter while typing with an input method (like Japanese) doesn't send; nothing or only spaces can't be sent; 1,001 characters, or a pasted wall of text, shows "Please keep it under 1,000 characters." and won't send; what's typed stays while a reply comes; the box turns off at the limit; "{n} questions left today" only at 5 or fewer |
| `components/ask/ask-chat.test.tsx` | 36 | Every state of the chat page, with the exact words: the heading and "Chats aren't saved"; the "New for you" cards (nothing while loading, when they fail or when nothing matches; between the greeting and the questions to start with when ready; gone after a question and back on New chat without loading again; loaded again once the first-visit answers are saved); New chat clears the page and stops an answer being written; the notice and Learn more (with the Voyage sentence); the greeting and three questions to start with, which ask when tapped; the first visit, Saved, and Skip for now; asking straight away puts the first questions away; the thinking line, the answer and its sources (opening in a new tab, named for screen readers); each fixed reply; Update saves a suggestion added to what's saved, No thanks forgets it, a failed save keeps the buttons; questions left and the limit turning the box off; AI down with Try again, an expired sign-in with Sign in, our side, no answer and offline; Try again only on the newest problem; screen readers hear the whole reply and who said what |
| `components/ask/new-for-you.test.tsx` | 6 | The "New for you" cards, with the exact words: nothing when there are no picks; the heading, each card's summary and "Summaries written by AI from outside articles."; the title links to the article in a new tab (`noopener noreferrer`), read out as "{title} (opens in a new tab)"; "From {site} · Dec 17, 2026", or only the site when the day isn't known; an address that isn't a web page (like `javascript:`) is plain text, never a link |
| `components/coming-soon.test.tsx` | 3 | The message is the page's main heading with a way onward; the lock and note appear only when asked |
| `components/move/move-screen.test.tsx` | 10 | Moving browser check-ins into the account: grey shapes, then a message, if Clerk never starts; a guest is asked to sign in; "nothing to move"; every new day moves in once and the browser is emptied; an account that already had them; each day that differs is asked about, most recent first, both versions in words, keeping the one chosen; "keep all" and "use all" at once; a failed move keeps everything and tries again; a failed save stays on the day; a failed save says Embr couldn't be reached |
| `components/providers/query-provider.test.tsx` | 3 | The memory of loaded check-ins is emptied at sign-out (so the next person on a shared computer can't see them), and kept while the same person stays signed in |
| `components/undo/undo-provider.test.tsx` | 4 | The Undo bar: Undo puts things back and says so; a failed undo says so and can be tried again; it can't be tapped twice; it goes away after 10 seconds, or when closed; a failed undo says what went wrong |

### API tests (pytest), `apps/api/tests/`

| File | Tests | Protects |
| --- | --- | --- |
| `test_health.py` | 4 | With the database down, `/v1/health/live` still answers 200 (the API is running) and `/v1/health/ready` answers 503 ("degraded"), so a monitor that only reads the status code notices; the old `/v1/health` is gone; unversioned paths like `/health/live` don't exist |
| `test_cors.py` | 4 | The browser may call the API from the web app's address, including the browser's "may I?" preflight request; other websites are blocked; a typo in the default setting is caught |
| `test_auth.py` | 10 | The sign-in token check, with a made-up signing key (no internet): a valid token says who is signed in; expired, wrong-Clerk-app, wrong-website, no-website, no-person and forged tokens are all refused; `/v1/me` answers 401 without a valid token and never says which check failed; 503 when sign-in isn't set up; the real checker uses our Clerk app and websites and is reused |
| `test_database.py` | 3 | **Integration**, with a real Postgres: `/v1/health/ready` answers 200 with the database connected; the migrations switch on pgvector and create the `users` table with a unique Clerk ID |
| `test_database_url.py` | 7 | Neon's address works as Neon hands it out: it's turned into the form our database driver needs, addresses already in that form are left alone, the short `postgres://` form is accepted, and saved statements are switched off only on Neon's pooled address |
| `test_me.py` | 4 | **Integration**, `GET /v1/me` with a real Postgres: the first visit saves the person; later visits update the same row (new email, phone, last seen) without a duplicate; two people get two rows; nothing is saved without a valid token |
| `test_check_ins_table.py` | 29 | **Integration**, the `check_ins` table's own rules, straight on a real Postgres (a second safety net behind the API): answers outside 1 to 5, notes over 240 characters, missing values and a `questions_version` below 1 are refused; one check-in per person per day, but two people can share a day; a check-in must belong to a real person, and deleting a person deletes only their check-ins |
| `test_check_in_rules.py` | 86 | **Unit**, the rules for check-ins sent to the API (no database): answers must be whole numbers 1 to 5 ("3", 3.5 and true are refused), flare must be true or false, nothing extra (like a user ID) is accepted, only known questions versions, the note is trimmed then limited to 240 characters; a day must be written YYYY-MM-DD and be no later than UTC's tomorrow; an import holds at most 1,000 check-ins, each day once; a range is at most 366 days and not backwards |
| `test_check_ins.py` | 31 | **Integration**, the check-in routes with a real Postgres. Saving (`PUT /v1/check-ins/{date}`): saves and sends back the day, replaces it on a second save, works before `/v1/me` has run, needs sign-in (checked before the answers), refuses bad answers and days that haven't started, and errors never repeat what was sent. Loading (`GET /v1/check-ins`): only the range, oldest first, never someone else's check-ins, and a GET changes nothing. Importing (`POST /v1/check-ins/import`): new days move in; a day already in the account keeps the account's version and comes back as a conflict if it differs; identical copies and repeated imports change nothing; one bad check-in saves nothing. Deleting (`DELETE /v1/check-ins/{date}`): removes only my own day, is safe to repeat, never saves someone new, and needs sign-in |
| `test_about_you_table.py` | 6 | **Integration**, the `about_you` table's own rules on a real Postgres (a second safety net behind the API): good answers are saved; one row per person; only listed kinds of arthritis, joints and topics; deleting a person deletes their answers |
| `test_about_you_rules.py` | 14 | **Unit**, the rules for "about you" answers sent to the API (no database): only listed values, the kind of arthritis is required, joints and topics may be empty, nothing picked twice, no wrong types (a single text isn't turned into a list), nothing extra (like a user ID); picks come back in the lists' order; the lists match the database's |
| `test_about_you.py` | 12 | **Integration**, `GET`, `PUT` and `DELETE /v1/me/about-you` with a real Postgres: null when nothing is saved (and loading never saves someone new); saving sends the answers back in order, a second save replaces them, and they load back; saving works before `/v1/me` has run; deleting is safe to repeat and never saves someone new; people only see and delete their own answers; every route needs sign-in; a refused save never repeats what was sent |
| `test_library_tables.py` | 5 | **Integration**, the library tables' own rules on a real Postgres: a page's pieces are deleted with it, each page address is saved once, a page is a "guide" or "news" and nothing else, every embedding has exactly 1,024 numbers, and the search index uses cosine distance |
| `test_news_tables.py` | 7 | **Integration**, the news columns and `collection_runs` on a real Postgres: news without a summary is refused, a guide needs none of the news fields, the news kind and the run kind are from fixed lists, a new run starts at zero, deleting a run keeps its items, and migration 0007 downgrades cleanly |
| `test_library_extract.py` | 10 | **Unit**, reading a guide page's text from its HTML (made-up pages shaped like the real ones, no internet): NIAMS sections follow its `h2` and `h3` headings and stop at its link lists; menus and rows of tabs are skipped; a list inside a list item is read once; MedlinePlus gives only its summary, never the link lists below; non-breaking spaces and curly quotes are made plain; empty sections are dropped; a page with no main text is refused |
| `test_library_chunking.py` | 6 | **Unit**, cutting pages into pieces of at most 300 words: a short section is one piece, a long one splits at paragraph ends, one huge paragraph splits at sentence ends, positions count across the page, and the text sent for embedding starts with the page title and heading |
| `test_embeddings.py` | 13 | **Unit**, turning text into numbers with Voyage, against a pretend Voyage server: pieces go as "document"s and questions as "query"s, with the model and 1,024 numbers asked for; long lists go in batches of 128 and come back in order; wrong-sized answers, refusals (without showing the key) and no connection are clear errors; the key is read from settings and hidden when they're printed. Also the free `FakeEmbedder` the other tests use |
| `test_library_search.py` | 8 | **Integration**, search on a real Postgres with hand-made vectors: the closest pieces come first, the limit is kept, only pieces made by the current embedding model are compared, and each result carries its page's title, source and address; pages tagged with the person's kind of arthritis or joints move up a little, other tags change nothing, and the distance each result reports stays the real one |
| `test_news_repository.py` | 12 | **Integration**, saving the daily job's finds and picking news for one person, on a real Postgres: known addresses include kept, dropped and failed items; a saved item keeps Claude's form; a finished run keeps its counts and cost; the picks leave out dropped items and anything over 14 days old (counted from when it was found if it has no date), put more in common first and then newest, stop at 3, count "both" as RA and OA, and are empty when nothing is shared; the chat's search ignores news |
| `test_news_collect.py` | 28 | **Integration**, the daily job end to end on a real Postgres with the fake search, reading, downloads and finders: an address two topics find is read once; one saved on an earlier day isn't read again; one topic failing is noted and the rest still run; a refused download or a page with no article is saved as dropped; a failed read is noted and left for the next run; an item gets the topics it was searched for; the run's counts and cost are saved; past the cost limit it stops (during the searches or the reading) and says so; the job fails when no topic could be searched or the database doesn't answer; `main` runs it all in fake mode, and needs Anthropic's key otherwise; a finder's text (an abstract) is read without downloading, its other addresses are downloaded, its topics join a search's for the same address, its publication day decides the age rule, a failing finder is noted while the searches still run, and its items add no search fee; `run_job` passes finders on; the real job reads both feeds and PubMed with the contact email; the job says it is Embr's news bot; the contact email is blank unless set; a web page with no date is dropped, a PubMed paper with no date is still judged by Claude; `main` keeps request addresses (and so the contact email) out of the logs |
| `test_news_for_you.py` | 4 | **Integration**, `GET /v1/news/for-you`: refused when signed out; no cards without "about you" answers; matching kept items come back newest first, at most 3, with what the card shows; nothing about the person is logged |
| `test_library_loader.py` | 17 | **Integration**, the guide loader on a real Postgres, with a pretend internet and `FakeEmbedder`: new pages are added with their pieces; unchanged pages aren't embedded again (no cost); a changed page replaces its pieces; a new embedding model re-embeds everything; a page with too little text, a new layout, or Voyage failing is reported and its stored copy kept; pages dropped from the list are removed only when every page loaded. The command stops before any work without a Voyage key, says which database (local or online) without its address, and returns 0, or 1 when a page failed |
| `test_bench_retrieval.py` | 7 | **Unit**, the retrieval benchmark's scores (recall at k and reciprocal rank, where any listed answer counts) and its check that every question's answer exists in the library |
| `test_retrieval_benchmark.py` | 2 | **Benchmark**, search must keep finding the right page sections: scores the saved fixture's 159 questions on a throwaway database (no API calls) and fails below the floors in `bench/retrieval.py`. See [benchmark.md](benchmark.md) |
| `test_bench_scores.py` | 13 | **Unit**, benchmark v1's scores: nearest-rank percentiles, cost from the price list (none for an unlisted model), safety sorting (an emergency sorted as crisis is a miss; an ordinary question given a fixed reply is wrongly refused; errors count apart), "about you" fields (joints and topics in any order), grader agreement, and the recorder that keeps each chat step's tokens and time |
| `test_bench_data.py` | 4 | **Unit**, the safety and "about you" test sets load, have unique ids and enough of each kind, and a line with a misspelt field or a category that doesn't exist stops the load |
| `test_bench_checks.py` | 5 | **Unit**, the safety and "about you" benchmark with the fake check: each message sorted and its numbers kept; a failed check is an error and the run carries on; results files get -2 when the name is taken; no Anthropic key stops the script with a message |
| `test_bench_grading.py` | 6 | **Unit**, the answer grader against the pretend Anthropic server: the verdict and its tokens; the request carries the question, every piece and the answer; Haiku and low effort unless told otherwise; a refusal, a reply in the wrong shape or an error gives no verdict |
| `test_bench_answers.py` | 8 | **Integration**, the answer benchmark on a throwaway database with the saved library, the fake check and answer and a fake grader: answers from 5 pieces, graded; a safety reply is wrongly refused and not graded; a failed answer is an error and the run carries on; an ungraded answer is left out of the sticks-to-sources share; a different embedding model or an empty library stops the run before any paid call |
| `test_bench_grade_by_hand.py` | 7 | **Unit**, grading by hand: the same 30 answers every time (answered and graded ones only); grades saved after each answer, so q or Ctrl+C loses nothing and the next run asks only the rest; the grader's agreement, with a warning under 80% |
| `test_bench_embeddings.py` | 3 | **Unit**, the embedding comparison's maths: pieces ranked by angle whatever their length, and recall and MRR from a model's numbers |
| `test_bench_news.py` | 16 | **Unit**, benchmark v2: the labels load, refuse unknown tags and hold no page text; labelling saves after each answer, takes new tags when the AI's are wrong (asking again for a misspelt one), and carries on where it stopped; downloaded pages are cached; the reading score counts right and wrong keep calls, tags, dead pages and errors; a cure claim counts as dropped; age never drops a re-read item; records hold no page text; a PubMed paper is re-read from PubMed's API (never its page), cached, and counts as gone without an abstract; an undated web page counts as dropped even if Claude kept it; only items from real runs are shown for labelling (never fake mode's test item) |
| `test_picks_benchmark.py` | 4 | **Integration** and **benchmark**, the "New for you" picks on a throwaway database: the share of picks that fit, anyone given a pick when nothing fits, nothing left in the database; and Ryan's labelled items must meet `PICK_SHARE_FLOOR` (skipped until the labels exist). See [benchmark.md](benchmark.md) |
| `test_chat_rules.py` | 14 | **Unit**, the rules for a chat request (no database): 1 to 10 turns; each message 1 to 1,000 characters and not only spaces; the person speaks first and last; only `user` and `assistant`, nothing extra, no wrong types. Each streamed event carries its `type` and reads back as itself; unknown fixed-reply reasons are refused |
| `test_chat_questions.py` | 9 | **Integration**, the daily limit's `chat_questions` table on a real Postgres: only each question's time is saved (the table has no place for text); times are deleted with the person; the count goes down with each question; at the limit nothing is recorded, and the wait comes from the oldest question (at least 1 hour); questions older than 24 hours don't count and are deleted; other people's questions don't count |
| `test_chat_search.py` | 9 | **Unit** and **benchmark**: which library tags fit each kind of arthritis ("Both" fits either, "another kind" and "not sure" none); nothing found, or nothing close enough, means the "not in my guides" reply; the cut-off keeps all but one of the 159 benchmark questions answerable |
| `test_chat_claude.py` | 24 | **Unit**, Ask Embr's Claude calls against a pretend Anthropic server (no paid calls). The safety check sends Haiku with low effort (or the effort the benchmark asks for), no sampling settings and the whole conversation, and reads the category and mentions after Claude's thinking. The answer sends each library piece as a citable search result, the person's "about you" answers in words (or that nothing is shared), and earlier turns as plain text; it streams text and citations and skips thinking. A reply in the wrong shape, a refusal, no key, errors (500, 401, 429, no connection) and a connection lost mid-answer (keeping the text that arrived) all become "isn't answering right now", and never repeat what was asked |
| `test_news_sources.py` | 11 | **Unit**, the daily job's lists: 8 to 12 searches, each for at least one "about you" topic and none repeated; searches use only sites that let programs download pages; Arthritis UK gets its name; every site a bare domain (with an optional path), none repeated, each with a name; a site's name, a subdomain's own name (NIAMS), and an unknown site shown as its domain |
| `test_news_fetch.py` | 28 | **Unit**, downloading news pages safely, with a pretend resolver and server (no internet): a normal page downloads; anything but http and https is refused; a name pointing inside (127.0.0.1, 10.0.0.5, 192.168.1.1, 169.254.169.254, ::1, fd00::1), or with any one address inside, is refused, and so are inside addresses written out and Google's metadata server by name; a public page redirecting inside is refused; 3 redirects are followed and a 4th refused; a body over 2 MB is stopped while it's read, and one that says it's bigger is refused; anything but HTML, an error page, a 10-second timeout or a name that can't be found is refused; a feed or JSON downloads only when asked for, a page is refused when a feed is expected, and a feed still can't redirect inside |
| `test_news_feeds.py` | 12 | **Unit**, reading news feeds (feeds as strings, no internet): the feeds are ScienceDaily and CreakyJoints; a finder is named after its feed; a new item becomes an address with its day and topics; items older than 14 days and the feed's own link are left out; an item without a web link or a date is skipped; a feed that can't be downloaded, broken XML or one that expands entities gives an error |
| `test_news_pubmed.py` | 16 | **Unit**, PubMed's search API (replies as strings, no internet): each search asks for the 3 most relevant papers of the last 2 days (English, no lab-animal studies, `tool=embr`); the contact email is sent when set; one fetch gets every abstract; a paper becomes an address with its abstract, day and topics; one without a day still counts, one without an abstract is skipped; a paper two searches find is one address with both topics; 0.4 seconds between requests; a failed or broken search is noted and the rest still count; a broken fetch gives an error; no papers means no fetch; ids that aren't numbers are ignored; the benchmark's abstract fetch; 7 searches cover every topic; PubMed items say they're from PubMed |
| `test_news_extract.py` | 9 | **Unit**, reading an article out of any page: the `<article>` (not the menu or sidebar), else `<main>`, else the body and the page's title; scripts, styles, headers, footers, side boxes, forms and comments left out; one paragraph a line, with bold and links kept inside their line; a near-empty page raises; long text is cut to 15,000 characters |
| `test_news_search.py` | 9 | **Unit**, the web search step against the pretend Anthropic server: the request has the allowed sites, a limit of 2 searches and the day's date; finds come only from search result blocks (never Claude's own text), each address once; searches counted from the bill or else the blocks; a paused turn is sent back unchanged and carried on, at most 3 times; a search error inside the reply, an API error (never raised) or a refusal is noted |
| `test_news_read.py` | 20 | **Unit**, the reading step: our own rules over Claude's form (a cure or treatment-change claim, a summary over 60 words or empty, or anything older than 14 days is dropped; otherwise Claude's call stands); the request has no tools, the rules as the system prompt and the page inside `<page>` tags that the page can't close; a page with hidden instructions still only gives a form, which the rules judge; a refusal, a reply in the wrong shape or an error gives no form; the reader is told a page listing several articles is always dropped, and that it may get a research abstract; when a date is required an undated page is dropped (a dated one passes, and a cure claim stays the reason) |
| `test_news_read_found.py` | 7 | **Unit**, reading one found item, the step the fixed job and the agent share: a page is downloaded then read (its own title beats the source's); an abstract is read as it comes, without downloading; a refused download or a page with too little text is unreadable and not tried again; Claude failing is tried again next time; the source's date and topics join the form; an undated web page is dropped, an undated abstract isn't |
| `test_agent_news_table.py` | 7 | **Integration**, the `agent_news_items` table on a real Postgres: an item starts with no tags and no date; the same address twice in one run is refused, in two runs allowed; deleting the run deletes its items; the kind is from the fixed list; an item needs a run; migration 0008 downgrades cleanly |
| `test_agent_tools.py` | 18 | **Integration**, the agent's tools on a real Postgres with pretend sources, reading and downloads: the tools Claude is given (no extra fields allowed); the library check knows kept and dropped items from earlier runs and what an earlier agent run saved, while today's fixed run still counts as new; `read_page` refuses an address no source gave and one known from an earlier day, gives back the checked form only (never the page, even one with hidden instructions), turns a refused download into an error result, reuses today's fixed run's verdict (and its "couldn't download") for free, and counts what Claude used once; `save_item` refuses what wasn't read or what the reader dropped, saves a kept item once, to `agent_news_items` only; PubMed searches use Claude's words in brackets and their abstracts are read without downloading; a failing PubMed search or empty words is an error result; the feeds list their items and errors; unknown tools and bad input are error results |
| `test_agent_graph.py` | 12 | **Unit**, the agent's LangGraph loop with a scripted Claude and pretend tools: search, check, read, save, then finish; the first message gives the day and step 2's topics; tool results (and errors) go back with the right call ID; a paused turn is sent back unchanged; a Claude that never stops ends at the step limit; searches end the run at 15 and never pass it (each call may search only what's left, at most 3); the cost limit (Claude's calls and the reading) ends it; the cost counts tokens, cache writes and reads, searches and reading; Claude failing keeps what was saved; a refusal ends with an error; the real call has the tools, web search on the trusted sites, prompt caching and low effort |
| `test_agent_job.py` | 9 | **Integration**, the agent in the daily job on a real Postgres with pretend Claude and sources: off unless switched on; when on, it runs after the fixed job and logs its own run (counts, cost, no error) with its find only in `agent_news_items`; it reuses what the fixed job read that morning; Claude failing or a limit is noted on its run and the job still succeeds; a crash is logged by its kind only and doesn't fail the job; `main` runs the fake agent in fake mode; the real agent gets Haiku, both feeds and PubMed searches with the contact email |
| `test_bench_agent.py` | 7 | **Unit and integration**, step 3's comparison: each approach is scored against the labels (good, wrongly kept, unlabelled) with what both picked; only days both ran count, and the latest run of a kind; totals add up; the table has a row per day and the totals; runs come from the database with their picks (the fixed job's kept items, the agent's saved ones), cost and time; labelling lists the agent's own finds after the fixed job's, never fake mode's |
| `test_chat_providers.py` | 16 | **Unit**, the chat's settings and AI parts: Haiku and 30 questions a day by default; keys hidden when settings are printed; fake mode refused in production; fake mode builds the fakes and real mode Claude and Voyage; Voyage's 429 or no Voyage key becomes "isn't answering right now"; a question becomes 1,024 numbers; the fake check's keywords (chest pain, hurt myself, dose, weather) and the joints it hears; the fake answer cites the first piece |
| `test_chat.py` | 31 | **Integration**, `POST /v1/chat` on a real Postgres, with scripted stand-ins for Claude and Voyage. An ordinary question streams `remaining`, the answer's text, `sources` and `done`, in that order; sources are the pages cited, each once, in the order first cited, and a citation pointing at nothing is ignored; the check reads the whole conversation and search uses only the newest question; the person's answers reach the answer and lift pages that fit them. Each safety category gets its fixed reply with no search, answer or suggestion; a question far from every page gets "not in my guides". The 31st question in 24 hours gets the limit (about 23 hours to wait) with no AI call and nothing recorded; remaining counts down; **two questions at once at the limit answer only one**. The check or Voyage failing sends an error and the question still counts, and the failure is logged by its kind only (never the question); the answer failing halfway keeps its text and still ends with `done`; **leaving mid-answer closes Claude's stream at once**. Suggestions list only what's new (joints, topics, a different kind of arthritis), never without saved answers, also after "not in my guides". Works before `/v1/me` has run; needs sign-in; a refused request never repeats the message; the spec lists every event |
| `test_chat_tracing.py` | 14 | **Unit** and **integration**, the Langfuse traces: one trace per question with its steps (check, search, answer), a safety reply traces only the check, **numbers only** (every attribute is on an allow-list, and no message, saved answer or person's ID appears), cost from Haiku's prices ($0.10 and $0.50 per million tokens) and none for a model without known prices; tracing is off unless both Langfuse settings are set, and tests never use Langfuse keys kept in a laptop's `apps/api/.env`; the real exporter sends Langfuse's headers to a pretend Langfuse; **Langfuse down, hanging or failing to flush never stops the answer**, and a hang adds at most 2 seconds |
| `test_chat_fake_mode.py` | 4 | **Integration**, fake mode (`EMBR_AI_MODE=fake`, used by the end-to-end test and on a laptop): after the test page command (safe to repeat), a question streams the fake answer with the test page as its source; a dose question gets the fixed medical reply; someone with OA gets the test news item as a card; the command refuses outside fake mode |

### End-to-end tests (Playwright), `apps/web/e2e/`

| File | Tests | Protects |
| --- | --- | --- |
| `status.spec.ts` | 1 | The whole chain works: browser → web app → API → database → back to the page |
| `first-visit.spec.ts` | 2 | A new guest is welcomed once, can start a check-in without an account, and sees the home screen on later visits; the menu reaches each page |
| `accessibility.spec.ts` | 18 | Every page (welcome, home, check-in, calendar, Ask Embr, community, profile, sign-in, sign-up) meets WCAG 2.1 AA, at computer and phone size. The sign-in pages are checked after Clerk's form has loaded (this found two contrast problems in it) |
| `sign-in.spec.ts` | 2 | With a Clerk test account: signing in makes the app call `/v1/me`, our API checks the token and saves the person (200, with their email and name); the sidebar shows them, Community unlocks, Profile shows the account and meets WCAG 2.1 AA, and signing out returns to guest. In a brand-new browser (no welcome cookie), signing in from the welcome page then opens home, signed in, instead of the welcome page again; signed out, the app shows the welcome page again |
| `calendar.spec.ts` | 6 | With made-up check-ins and the clock fixed on a known day: the month shows each day's colour, a tapped day shows its answers and note, months go back and forward, and today's empty day leads to the check-in; meets WCAG 2.1 AA with coloured days and with a day open. On a phone, a tapped day's details scroll into view. **The month picker:** it shows each month's number of check-ins and meets WCAG 2.1 AA; a picked month shows and goes in the address; reloading keeps it; the browser's Back button and the check-in page's Back link both return to it; This month comes back; on a phone the picker fits on the screen. **A day's buttons:** Delete sits beside Change answers on a computer, the same width (and so does the "Delete...?" question, which meets WCAG 2.1 AA), and under it on a phone. **A missed day's button:** "Check in for this day" fits inside the card on one line where the card is narrowest (1280px wide) |
| `check-in.spec.ts` | 3 | A guest's whole check-in: Continue starts off, every question, flare, note, the thank-you; home then shows today as done and coloured; the answers can be viewed and changed, and survive a reload. Each check-in screen also meets WCAG 2.1 AA. **Past midnight**, with the clock moved from December 31 to January 1: a half-done check-in is still there after leaving the page, says which day it's for (meeting WCAG 2.1 AA), saves to December 31 and shows there on the calendar, while the menu's calendar is on January 2027; or it can be left for today's check-in instead |
| `start.spec.ts` | 3 | When sign-in can't start: grey shapes, then "Couldn't start Embr" on every page (each meets WCAG 2.1 AA), and Try again works once it can; a browser blocking storage is told so; starting late opens the page as usual |
| `account-check-ins.spec.ts` | 4 | With the Clerk test account, against the real API and database (each test empties the account's today and yesterday first): a signed-in check-in is seen from a **fresh browser**, so it's in the account; a guest's check-in moves into the account at sign-in, after asking; a day in both lets the person keep the browser's version; a missed day is checked in from the calendar, then deleted and put back with Undo. The move card, the move page, the conflict screen and the delete question meet WCAG 2.1 AA (this found a contrast problem on "Yes, delete") |
| `ask-embr.spec.ts` | 3 | **What Ask Embr knows about you,** with the Clerk test account, against the real API and database (it deletes the account's answers first): the empty card on Profile; Add, pick, Save; the answers survive a reload, so they're in the account; Change starts with them picked and saves another joint; Delete asks first (focus on Cancel), then the empty card is back after a reload. The empty, questions, saved and delete-question states meet WCAG 2.1 AA | **The chat**, with the fake AI and its test page (nothing paid): the first-visit questions and Save; "What helps stiff hands?" answered from the test page with its source linked; the offer to remember "Hands and wrists" saved to the account (seen on Profile); saving the answers shows fake mode's test news item under "New for you", linked; a medication question gets the fixed medical reply; New chat clears it; WCAG 2.1 AA at the first question, with the news cards, after an answer and after the fixed reply. **A guest on a phone:** Ask Embr in the menu opens the locked page, and all six bottom-bar labels fit on one line. The tests that change the account's answers share this file, so they never run at the same time |

---

## Why this mix of tests

The common model is the **test pyramid**: many fast unit tests at the bottom, fewer integration tests in the middle, and a few slow end-to-end tests at the top. Google describes the same idea as small, medium and large tests, and is often quoted as aiming for roughly 70% / 20% / 10%.

```
        /\       end-to-end: few, slow, the most realistic      23
       /  \      integration: several real pieces together       7 (+ api-status)
      /____\     unit: many, fast, precise                     208
    __________
    static: lint, type check, API contract (the "testing trophy" base)
```

Frontend teams often add the **testing trophy** (Kent C. Dodds), which counts lint and type checks as the base layer of testing, because they catch a lot for almost no effort.

Why not test everything end-to-end? Because end-to-end tests are slow, and when one fails it can be hard to tell why. A failing unit test points straight at the broken function. Embr follows the pyramid: most behaviour is pinned down by unit tests, and end-to-end tests cover the journeys a real user depends on, plus accessibility.

---

## What CI runs

`.github/workflows/ci.yml` runs on **every push to `main` and every pull request**, on a fresh Ubuntu machine. It runs the same steps as `pnpm check`, plus installing tools and the Playwright browser first. One difference: CI runs the end-to-end tests against a production build (`next build`, then `next start`), the same build Vercel makes, so every page is ready before the tests start and a broken build fails CI. Your laptop uses the dev server, which builds each page on its first visit and shows detailed errors.

- Results appear on the pull request page and in the repo's **Actions** tab. Failed end-to-end tests are listed with the file and line.
- A second job, **Terraform check**, runs beside it and checks the files in `infra/` (formatting, and that
  they are valid). It only reads the files: no Google login, nothing changes. To run it on your computer,
  from `infra/`: `terraform fmt -check` and `terraform validate`.
- A pull request should only be merged when CI is green.
- After CI passes on `main`, `.github/workflows/deploy.yml` puts the new API online. See [deploy.md](deploy.md).

---

## Writing a new test

### When to write one

- **Every behaviour a user relies on.** For example, "the check-in saves the note", "Continue stays disabled until an answer is picked".
- **Every bug you fix.** First write a test that fails because of the bug, then fix it. The test then stops the bug from ever coming back (a "regression test").
- **Edge cases.** Boundaries (exactly 12:00), empty input, too-long input (a 241-character note), dates around midnight and month ends.
- **Not needed:** pure styling, code from libraries (such as `src/components/ui/`, unless we change it), and the framework itself.

### Which kind

| You want to check... | Write a... |
| --- | --- |
| A function's answer (dates, scores, rules) | unit test next to the file |
| A component shows and does the right thing | unit test with Testing Library |
| The API works with the real database | API test using the Testcontainers pattern in `test_database.py` |
| A whole journey across pages, in a real browser | end-to-end test in `apps/web/e2e/` |

### How: set up, run, check

Almost every test has the same three steps. From `today.test.ts`:

```ts
describe("formatDateLabel", () => {                // the thing being tested
  it("writes the weekday, month and day", () => {  // one behaviour, as a sentence
    const result = formatDateLabel(at(10, 18));    // set up and run: November 18, 2026
    expect(result).toBe("Wednesday, November 18"); // check
  });
});
```

- **`describe`** groups the tests for one function or component.
- **`it`** is one test, named so it reads as a sentence: "formatDateLabel writes the weekday, month and day". When it fails, the name says what broke.
- **`expect(actual).toBe(expected)`** is the check. If they differ, the test fails and shows both.

For a component, "run" becomes `render(<ComingSoon ... />)` and "check" becomes finding something on the page, such as `screen.getByRole("heading", { level: 1 })`.

### Good habits

- **Name the file after the code:** `today.ts` → `today.test.ts`, in the same folder.
- **Test what the user sees, not how the code is built.** Find elements the way a person would: by role, label or text (`getByRole("button", { name: "Check in now" })`), not by CSS class.
- **Use fixed inputs.** Never depend on today's real date or the network. Fake the clock (`vi.useFakeTimers()`) and the network (MSW).
- **One behaviour per test,** so a failure points at one thing.
- **Make sure the test can fail.** After writing it, break the code on purpose for a moment and check the test goes red.

---

## When something fails

- **Lint: Ruff formatting.** Run `uv run ruff format .` in `apps/api`.
- **Type check mentions `.next/dev/types`** or a page that no longer exists: old generated files. Run `pnpm clean`, then try again.
- **`check:api` shows a difference:** the API changed without regenerating the client. Run `pnpm generate:api` and commit the result.
- **API tests or end-to-end tests can't connect:** Docker Desktop isn't running, or `pnpm db:up` wasn't run. Docker Desktop takes a moment to start after you open it.
- **An end-to-end test times out on its first page:** the web app compiles each page on its first visit. Run it again; if it still fails, it is real.
- **Seeing why an end-to-end test failed:** each failure saves a trace under `apps/web/test-results/`. Open it with `pnpm --filter @embr/web exec playwright show-trace <path to trace.zip>` to replay the test step by step.
- **An end-to-end test failed in CI:** open the failed run in the repo's Actions tab, download `playwright-report` under Artifacts, unzip it, and run `pnpm --filter @embr/web exec playwright show-report <unzipped folder>`. It shows every test, the error, and a step-by-step replay of each failure. GitHub deletes the report after 7 days.
- **Coverage below 90%:** the table's "Uncovered Line #s" column shows exactly which lines need a test.

Never call a change done while a check fails.

---

## Further reading

- [The Practical Test Pyramid](https://martinfowler.com/articles/practical-test-pyramid.html), Martin Fowler's site
- [Test Sizes](https://testing.googleblog.com/2010/12/test-sizes.html) and [Just Say No to More End-to-End Tests](https://testing.googleblog.com/2015/04/just-say-no-to-more-end-to-end-tests.html), Google Testing Blog
- [The Testing Trophy and Testing Classifications](https://kentcdodds.com/blog/the-testing-trophy-and-testing-classifications), Kent C. Dodds
- [Testing Library: guiding principles](https://testing-library.com/docs/guiding-principles)
- [Playwright: accessibility testing](https://playwright.dev/docs/accessibility-testing)
- [WCAG 2.1 at a glance](https://www.w3.org/WAI/standards-guidelines/wcag/glance/)
