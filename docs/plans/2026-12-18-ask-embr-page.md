# Ask Embr page (pull request 4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The `/ask` page where signed-in people chat with Ask Embr: the first-visit questions, the streamed answers with sources, the safety replies, the "about you" suggestion, the notice, and an "Ask" item in the menu.

**Architecture:** Web only (`apps/web`), on top of `POST /v1/chat` from PR #20. The pure rules and wording live in `lib/chat.ts`, reading the stream in `lib/chat-api.ts`, the conversation's state in `lib/use-ask-embr.ts`, and the screens in `components/ask/`. Nothing is saved: the conversation lives in React state and is gone when the page closes. The end-to-end test runs the API with the fake AI, so it costs nothing.

**Tech Stack:** Next.js 16, React 19, TypeScript, Tailwind, TanStack Query (only for "about you"), zod, `openapi-fetch` (`parseAs: "stream"`), Vitest + Testing Library + msw, Playwright + axe.

**Spec:** `docs/ai-informant-design.md` (sections "The chat (step 1)", "Screens and wording", "The menu"). Also the notes in `docs/plans/2026-12-17-ask-embr-chat-api.md`, "For pull request 4".

## Global Constraints

- The API's rules: at most 10 turns, each at most 1,000 characters; the first and last turn are the person's (`user`).
- Events arrive as `remaining` first, then `fixed`, `error`, or `text` pieces then `sources`, maybe `suggestion`, and `done` last. A stream that ends without `done` is an error. Lines starting with `:` are keep-alive comments, skipped.
- JavaScript counts an emoji as 2 characters where Python counts 1, so the browser's length check stops at or before the API's. That is safe; keep it.
- The safety wording (emergency, crisis, medical) is copied word for word from the spec. The API never sends wording; the website owns it.
- The notice keeps the Voyage sentence ("Voyage AI may use your messages to improve its models.") until Ryan opts out.
- Look: the current app (`docs/design.md`: every screen keeps its current look; Nunito, Embr's colours from `globals.css`, `ANSWER_BUTTON`, `Button` sizes `xl`/`2xl`, cards with `rounded-[28px]`). Invoke the `frontend-design` skill before writing screen code.
- Accessibility: WCAG 2.1 AA (axe in the end-to-end test); every control has a name that contains its visible words (voice control says the full words, for example "Ask Embr").
- No commits during the build. Ryan reviews the changed files first; the suggested commit split is at the end.

## Every state and its wording

The spec's table (approved), with the wording this plan adds marked **new** for Ryan to check.

| State | When | What people see |
| --- | --- | --- |
| Loading | Account or "about you" still loading | The existing loading shapes (`WaitForAccount`, then `LoadingOutline` labelled "Loading Ask Embr") |
| Couldn't load **(new)** | "About you" failed to load | "Couldn't load Ask Embr. Please try again." Button: "Try again". Signed out: "Your sign-in has expired. Sign in again to use Ask Embr." and no button |
| Guest | Not signed in | Locked page (`ComingSoon`, `locked`). Kicker: "Ask Embr, for members". Title: "Questions about living with arthritis?" Body: "Ask Embr answers from trusted health guides and brings you what's new for you. Sign in to start." Button: "Sign in to unlock". Note: "Free to join." |
| Page top **(new heading)** | Signed in | Heading "Ask Embr". Button "New chat". Under it: "Chats aren't saved. Leaving this page clears it." |
| Notice | Always, above the message box | "General information, not medical advice. Messages go to our AI providers and aren't saved by Embr." Button: "Learn more" |
| Notice, expanded | "Learn more" tapped | "Ask Embr answers from trusted health guides, such as the US National Institutes of Health. It isn't a doctor and can't give medical advice. To write answers, your messages and your 'about you' answers are sent to our AI providers, Anthropic and Voyage AI, under their privacy policies. Embr doesn't save your chats; they're cleared when you leave this page. Your check-ins are never shared with the AI. Voyage AI may use your messages to improve its models." |
| First visit, question 1 | No "about you" answers yet | "Hi! I'm Embr's assistant. I answer questions about living with arthritis, using trusted health guides. Three quick questions first, so I can point you to what fits you. Which kind of arthritis do you have?" Buttons: "Rheumatoid arthritis (RA)", "Osteoarthritis (OA)", "Both", "Another kind", "Not sure". Button styled as a link: "Skip for now". Tapping an answer goes straight to question 2 |
| First visit, question 2 | After question 1 | "Which joints bother you most? Pick any." The joints list, then "Done" (picking none is fine) |
| First visit, question 3 | After question 2 | "What would you like to hear about? Pick any." The topics list, then "Done" |
| Confirm | After question 3 | "Here's what I'll remember: {condition} · {joints} · {topics}." (an empty part is left out; "Both" reads "Both RA and OA"). Buttons: "Save" and "Change" (back to question 1, picks kept) |
| Saved | Save worked | "Saved. You can change or delete this on your Profile page any time." Then the "Ready, empty" greeting |
| Save failed **(new for the chat)** | Save refused or API down | "Couldn't save that. Please try again." (signed out: "Your sign-in has expired. Sign in again to save this.") Save stays |
| Skipped | "Skip for now" tapped | "No problem. You can ask me anything about living with arthritis." Then three general suggested questions **(new)**. Asked again next visit |
| Sending during setup **(new behaviour)** | A question is sent while the first-visit questions show | The questions go away (like "Skip for now", without the "No problem" line) and the question is asked |
| Ready, empty | Answers saved, no messages yet | "Hi {first name}. Ask me anything about living with {RA / OA / RA and OA / arthritis}." No name: "Hi there. …" **(new)**. Three suggested questions as buttons; tapping one asks it |
| Message box | Always | Placeholder: "Ask about living with arthritis". Screen-reader name **(new)**: "Your question". Button: "Send". Enter sends, Shift+Enter makes a new line |
| Too long | Over 1,000 characters | "Please keep it under 1,000 characters." Send turned off |
| Thinking | After sending, before text arrives | "Looking through trusted guides…" |
| Answer | Text arrives | The answer as it's written, then "Sources": each "{page title} · {source}", opening in a new tab (screen readers also hear "(opens in a new tab)" **(new)**) |
| Not in the guides | `fixed`, `not_in_guides` | "I couldn't find that in my trusted guides, so I'd rather not guess. Your doctor, nurse or pharmacist can help with this one." |
| Medical advice | `fixed`, `medical` | "I can't help with medication, diagnosis or treatment decisions. Your doctor or pharmacist knows your situation and can help with that. I'm happy to share general information about living with arthritis." |
| Emergency | `fixed`, `emergency` | "This could be urgent. If you have chest pain, trouble breathing or feel very unwell, call 911 or go to the nearest emergency department now. If a joint has suddenly become hot, red and very swollen, especially with a fever, get medical care today." |
| Crisis | `fixed`, `crisis` | "I'm really sorry you're going through this. You don't have to face it alone. In Canada or the US, call or text 9-8-8 any time to talk to someone who can help. If you're in danger right now, call 911." |
| Off topic | `fixed`, `off_topic` | "I can only help with questions about living with arthritis. Try asking about exercise, sleep, or gadgets that make daily tasks easier." |
| Suggested update **(new wording)** | `suggestion` after an answer | "Want me to remember this? Add: Knees, Sleep and energy." A new condition: "Want me to remember this? Change to: Osteoarthritis (OA)." Both: "… Change to: Osteoarthritis (OA). Add: Knees." Buttons: "Update" and "No thanks" |
| Suggestion saved / failed | "Update" tapped | The "Saved" line above, or the "Save failed" line with the buttons kept. "No thanks" removes the question |
| Few left **(new for 1 and 0)** | 5 or fewer left | Small text under the box: "{n} questions left today" ("1 question left today", "0 questions left today") |
| Limit reached | `fixed`, `limit` | "You've reached today's limit of 30 questions. You can ask again in about {n} hours." ("about 1 hour" for 1). Message box turned off until "New chat" |
| AI down | `error` event, or the stream ends without `done` | Any half-written answer is removed. "Ask Embr isn't answering right now. Please try again in a few minutes." Button: "Try again" (asks the same question again) |
| Signed out **(new)** | The API answers 401 | "Your sign-in has expired. Sign in again to use Ask Embr." Button: "Sign in" (to `/sign-in`), no Try again |
| Our side **(new)** | The API answers another error | "Something went wrong on our side. Try again in a moment." Button: "Try again" |
| API down | No answer, browser online | "Couldn't reach Embr. Check your internet connection, then try again." (the existing words) Button: "Try again" |
| Offline | No answer, `navigator.onLine` is false | "You seem to be offline. Check your connection and try again." Button: "Try again" |
| New chat | "New chat" tapped | Stops any answer being written, clears the page, back to the greeting (or question 1) |
| Menu, computers | Sidebar | "Ask Embr" between Calendar and Community, with a lock for guests ("Ask Embr (needs an account)") |
| Menu, phones | Bottom bar | A 6th slot "Ask" between Calendar and Community; its name is "Ask Embr". Every label fits on one line at 390px |
| Profile, empty | No answers saved | "Nothing saved yet. Ask Embr will ask you a few quick questions the first time you open it." (the Add button stays) |

**Suggested questions (new, for Ryan to check).** The first picked joint's question, then the first picked topic's, then general ones until there are three, no repeats.

| Pick | Question |
| --- | --- |
| Hands and wrists | What helps with stiff hands in the morning? |
| Knees | What exercises are good for sore knees? |
| Hips | How can I make walking easier with sore hips? |
| Back and neck | What helps with a stiff back or neck? |
| Feet and ankles | What shoes help with sore feet? |
| Shoulders | How can I ease sore shoulders? |
| Elbows | What helps with sore elbows? |
| Gadgets and tools | What gadgets make everyday tasks easier? |
| Exercise and movement | What kinds of exercise are good for arthritis? |
| Research news | What treatments are there for {RA / OA / arthritis}? |
| Sleep and energy | How can I sleep better with joint pain? |
| Work and travel | How can I manage arthritis at work? |
| Mood and coping | How can I cope with the stress of arthritis? |
| General (in order) | What is {RA / OA / arthritis}? · How can I stay active with arthritis? · What can I do during a flare? |

("RA and OA" reads "arthritis" in these questions.) Once live, Ryan tries each on the real site; any that get "not in my guides" are swapped.

## Review Focus

1. **The stream cut off partway** (a network drop after some text): the half answer goes, the AI-down message shows, and "Try again" asks once, without showing the question twice.
2. **Leaving the page or "New chat" while an answer is written:** the request is stopped (aborted), no error shows, and nothing updates after the page is gone.
3. **More than 10 turns:** only the last 10 are sent, the first is the person's, safety replies are included and error lines are not.
4. **Sending twice fast** (double Enter, or a suggested question tapped twice): one request.
5. **Pasted text far over 1,000 characters, or emoji near the limit:** the too-long line shows and Send stays off; the API never gets a 422 from a message the box let through.

Each has a test in the task that owns it (marked "Review Focus").

---

### Task 0: Branch and to-do lists (done while writing this plan)

- [x] `feature/ask-embr-page` from `main` at `32d85fe`.
- [x] "Step 1, the chat API" moved from `TODO.md` to `DONE.md` (2026-12-18, PR #20); the page's to-do points at this plan.

### Task 1: The chat's rules and wording

**Files:**
- Create: `apps/web/src/lib/chat.ts`
- Test: `apps/web/src/lib/chat.test.ts`

**Interfaces:**
- Consumes: `ApiChatTurn`, `ApiChatEvent` (`@embr/api-client`); `AboutYou`, `Condition`, `JOINTS`, `TOPICS`, `CONDITIONS`, `conditionLabel`, `labelsOf` (`lib/about-you.ts`); `Problem`, `problemText` (`lib/problems.ts`).
- Produces:
  - `MAX_CHARACTERS = 1000`, `MAX_TURNS = 10`, `DAILY_LIMIT = 30`
  - `type Source = Extract<ApiChatEvent, { type: "sources" }>["sources"][number]`
  - `type Suggestion = Omit<Extract<ApiChatEvent, { type: "suggestion" }>, "type">`
  - `type FixedReason = Extract<ApiChatEvent, { type: "fixed" }>["reason"]`
  - `type ChatProblem = "ai" | "offline" | "unreachable" | "server" | "signed-out"`
  - `type Message = { id: string } & ({ kind: "question"; text: string } | { kind: "answer"; text: string; sources: Source[] } | { kind: "fixed"; reason: FixedReason; retryInHours: number | null } | { kind: "suggestion"; suggestion: Suggestion } | { kind: "problem"; problem: ChatProblem })`
  - `turnsToSend(messages: Message[]): ApiChatTurn[]`
  - `fixedText(reason: FixedReason, retryInHours: number | null): string`
  - `problemLine(problem: ChatProblem): string`
  - `conditionWords(condition: Condition | undefined): string` ("RA", "OA", "RA and OA", "arthritis")
  - `greeting(name: string | null, aboutYou: AboutYou | null): string`
  - `suggestedQuestions(aboutYou: AboutYou | null): string[]` (always 3)
  - `rememberText(answers: AboutYou): string`, `suggestionText(suggestion: Suggestion): string`, `withSuggestion(saved: AboutYou, suggestion: Suggestion): AboutYou`
  - `leftText(left: number | null): string | null` (null above 5 or when unknown)
  - `isTooLong(text: string): boolean`

- [ ] **Step 1: Write the failing tests** in `chat.test.ts`. Assertions, with the exact wording from the table above:
  - `fixedText` for each of the six reasons; `limit` with 5 hours gives "…in about 5 hours.", with 1 gives "…in about 1 hour."
  - `problemLine` for each `ChatProblem` (`unreachable` and `server` reuse `problemText`'s words).
  - `turnsToSend` (Review Focus 3): questions become `user`, answers and fixed replies become `assistant` (the fixed reply's own words), suggestions and problems are left out; 12 alternating turns give the last 10 starting with `user`; a list whose 10-turn cut starts on an answer drops that answer (9 sent).
  - `greeting("Ryan Li", {condition: "oa", …})` → "Hi Ryan. Ask me anything about living with OA."; `greeting(null, null)` → "Hi there. Ask me anything about living with arthritis."; `both` → "RA and OA".
  - `suggestedQuestions`: knees + sleep → [knees, sleep, "What is OA?"]; nothing picked with `ra` → the three general ones with RA; `null` → general with "arthritis"; `both` + research news → "What treatments are there for arthritis?"; never repeats.
  - `rememberText` with and without joints and topics; `suggestionText` for joints only, condition only, both; `withSuggestion` replaces the condition only when given and adds joints and topics in the lists' order without repeats.
  - `leftText(6)` → null, `leftText(5)` → "5 questions left today", `1` → "1 question left today", `0` → "0 questions left today", `null` → null.
  - `isTooLong("a".repeat(1000))` false, 1001 true; `"😀".repeat(500)` (1,000 in JavaScript) false, `"😀".repeat(501)` true (Review Focus 5).
- [ ] **Step 2: Run them and watch them fail.** `pnpm --filter @embr/web exec vitest run src/lib/chat.test.ts`. Expected: FAIL, module not found.
- [ ] **Step 3: Write `lib/chat.ts`.** The wording is copied from the table; the suggested questions are a `Record<Joint | Topic, (words: string) => string>`.
- [ ] **Step 4: Run them again.** Expected: PASS.

### Task 2: Reading the stream

**Files:**
- Create: `apps/web/src/lib/chat-api.ts`
- Modify: `apps/web/src/test/server.ts` (a default `POST /v1/chat` handler and a `chatStream(events, { cut?: boolean, comments?: boolean })` helper that answers `text/event-stream`)
- Test: `apps/web/src/lib/chat-api.test.ts`

**Interfaces:**
- Consumes: `api`, `send`, `refused`, `signedIn` (`lib/api.ts`); `CheckInsError` (`lib/problems.ts`); `ApiChatTurn`, `ApiChatEvent`.
- Produces:
  - `chatEventSchema` (zod, discriminated on `type`), with a compile-time check that `z.infer<typeof chatEventSchema>` equals `ApiChatEvent` (it stops compiling if the API changes)
  - `class ChatCutOffError extends Error` (the stream ended without `done`, or sent something that isn't an event)
  - `askEmbr(token: string, turns: ApiChatTurn[], signal?: AbortSignal): AsyncGenerator<ApiChatEvent>`: posts through the shared client (`parseAs: "stream"`, `signal`), throws `CheckInsError` (`unreachable`, `signed-out`, `server`) like the other API calls, yields each event, and throws `ChatCutOffError` if `done` never came
  - `readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<unknown>`: the server-sent events reader (events end at a blank line; `data:` lines joined; `:` lines skipped; pieces split across chunks put back together)

- [ ] **Step 1: Write the failing tests:**
  - `readEvents`: two events in one chunk; one event split across three chunks (including in the middle of a multi-byte character such as "·"); a `: ping` line skipped; `\r\n` line endings.
  - `askEmbr`: sends `{ messages }` with the `Authorization` header; yields `remaining`, `text`, `sources`, `done` in order; a stream ending after `text` with no `done` throws `ChatCutOffError` after yielding the text (Review Focus 1); a line that isn't JSON, or an event of an unknown `type`, throws `ChatCutOffError`; 401 throws `signed-out`; 500 and 422 throw `server`; a network error throws `unreachable`.
- [ ] **Step 2: Run and watch them fail.** `pnpm --filter @embr/web exec vitest run src/lib/chat-api.test.ts`. Expected: FAIL, module not found.
- [ ] **Step 3: Write `lib/chat-api.ts` and the `server.ts` helper.**
- [ ] **Step 4: Run again.** Expected: PASS. Also `pnpm --filter @embr/web typecheck` (the type check is part of this task).

### Task 3: The conversation's state

**Files:**
- Create: `apps/web/src/lib/use-ask-embr.ts`
- Test: `apps/web/src/lib/use-ask-embr.test.tsx`

**Interfaces:**
- Consumes: `askEmbr`, `ChatCutOffError` (Task 2); `Message`, `turnsToSend`, `ChatProblem` (Task 1); `useAuth` and `tokenFrom` (like `use-about-you.ts`); `problemOf`.
- Produces: `useAskEmbr(): AskEmbr` with
  - `messages: Message[]`
  - `busy: "thinking" | "answering" | null` ("thinking" until the first `text` or `fixed`)
  - `left: number | null` (from `remaining`; kept through "New chat")
  - `limitReached: boolean` (the newest message is a `fixed` `limit`)
  - `announcement: string` (for a screen-reader status line: "Looking through trusted guides…" while thinking, then the whole reply once it's finished, never each piece)
  - `ask(question: string): void` (ignored while busy), `retry(): void` (removes the problem line and sends the same turns again), `newChat(): void` (stops the request, clears `messages`)
  - `dismiss(id: string): void` (removes one message; used by "No thanks" and after a suggestion is saved)

- [ ] **Step 1: Write the failing tests** (render the hook with the existing test providers and the fake Clerk; msw streams):
  - Asking adds the question, `busy` is "thinking", then "answering" on the first text; text pieces join into one answer; `sources` fill it; `suggestion` adds its message; `done` ends with `busy` null; `left` follows `remaining`.
  - A `fixed` reply becomes a fixed message; `limit` sets `limitReached`.
  - An `error` event, and a stream with no `done`, remove the half answer and add a problem `ai` (Review Focus 1). `retry()` sends the same turns once and the question shows once.
  - 401 gives `signed-out`; a network failure gives `unreachable`, or `offline` when `navigator.onLine` is false.
  - `ask` twice before the first reply sends one request (Review Focus 4).
  - `newChat()` while answering stops the request: no problem message, `messages` empty; unmounting while answering logs no React warning and adds nothing (Review Focus 2).
  - The second question sends the first question and its answer too.
- [ ] **Step 2: Run and watch them fail.** `pnpm --filter @embr/web exec vitest run src/lib/use-ask-embr.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Write the hook.** A reducer for `messages`; one `AbortController` per question kept in a ref, aborted by `newChat` and on unmount; an abort is never shown as a problem.
- [ ] **Step 4: Run again.** Expected: PASS.

### Task 4: The menu item, the page and the guest screen

**Files:**
- Modify: `apps/web/src/components/shell/app-nav.tsx`, `app-nav.test.tsx`
- Create: `apps/web/src/app/(app)/ask/page.tsx` (metadata title "Ask Embr"), `apps/web/src/components/ask/ask-screen.tsx`
- Test: `apps/web/src/components/ask/ask-screen.test.tsx`

**Interfaces:**
- Produces: `NavItem` gains `shortLabel?: string` (the phone bar's word; the link's name stays `label`); `NAV_ITEMS` gets `{ href: "/ask", label: "Ask Embr", shortLabel: "Ask", icon: MessageCircle, needsAccount: true }` between Calendar and Community; the bottom bar becomes `grid-cols-6`. `AskScreen()` handles loading, guest, "about you" loading and failed, and renders `AskChat` (Task 6) when ready.

- [ ] **Step 1: Write the failing tests:** the sidebar shows "Ask Embr" fourth, with a lock and the name "Ask Embr (needs an account)" for guests; the bottom bar shows the word "Ask" with the name "Ask Embr", 6 links; `AskScreen` shows the loading shape, the guest page's exact words with "Sign in to unlock" linking to `/sign-in`, the loading shape while "about you" loads, and "Couldn't load Ask Embr. Please try again." with a working "Try again" when it fails (signed-out wording without the button).
- [ ] **Step 2: Run and watch them fail.** `pnpm --filter @embr/web exec vitest run src/components/shell src/components/ask`. Expected: FAIL.
- [ ] **Step 3: Build them** (`AskChat` can be a stub that renders the heading until Task 6).
- [ ] **Step 4: Run again.** Expected: PASS.

### Task 5: The first-visit questions, and the Profile's empty text

**Files:**
- Create: `apps/web/src/components/ask/first-visit.tsx`
- Modify: `apps/web/src/components/account/about-you-card.tsx`, `about-you-card.test.tsx` (the empty text from the table)
- Test: `apps/web/src/components/ask/first-visit.test.tsx`

**Interfaces:**
- Consumes: `PickAny`, `ANSWER_BUTTON`, `useAboutYouActions().save`, `rememberText` (Task 1).
- Produces: `FirstVisit({ onDone }: { onDone: (how: "saved" | "skipped") => void })`. One step shows at a time, inside an Ask Embr message; focus moves to each new question's text (like `AboutYouCard`'s `focusTitle`).

- [ ] **Step 1: Write the failing tests:** question 1's exact words and five buttons; tapping "Osteoarthritis (OA)" shows question 2; "Done" with nothing picked goes on; the confirm line leaves out empty parts and says "Both RA and OA"; "Change" goes back with the picks kept; "Save" sends `{condition, joints, topics}` and calls `onDone("saved")`; a 500 shows "Couldn't save that. Please try again." and keeps Save; a 401 shows the sign-in sentence; "Skip for now" calls `onDone("skipped")` and saves nothing; focus is on each new question. The Profile card's empty state shows the new sentence.
- [ ] **Step 2: Run and watch them fail.** `pnpm --filter @embr/web exec vitest run src/components/ask/first-visit.test.tsx src/components/account/about-you-card.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Build it.**
- [ ] **Step 4: Run again.** Expected: PASS.

### Task 6: The chat screen

**Files:**
- Create: `apps/web/src/components/ask/ask-chat.tsx` (page top, conversation, greeting and suggested questions, the box), `conversation.tsx` (the messages: question, answer with sources, fixed reply, suggestion prompt, problem with its button), `message-box.tsx` (box, Send, too long, few left, turned off at the limit), `ai-notice.tsx`
- Test: `apps/web/src/components/ask/ask-chat.test.tsx`, `message-box.test.tsx`

**Interfaces:**
- Consumes: `useAskEmbr` (Task 3), `FirstVisit` (Task 5), `useAboutYou`, `useAboutYouActions`, `useAccount`, everything in `lib/chat.ts`.
- Produces: `AskChat({ aboutYou }: { aboutYou: AboutYou | null })`.
- Layout: messages in a column (the person's on the right, Ask Embr's on the left); the notice and the box stick to the bottom of the screen (above the phone bar, which is 72px tall); a visually hidden `role="status"` line reads out `announcement`. The answer text keeps its line breaks (`whitespace-pre-line`), no markdown.

- [ ] **Step 1: Write the failing tests**, one per row of the table that this screen owns: page top and "New chat" (clears, and stops an answer being written); the notice and "Learn more" (`aria-expanded`, the full text with the Voyage sentence); the greeting with and without a name; three suggested questions that ask when tapped; first visit shown when nothing is saved, and the "Saved" line then the greeting; "Skipped" then general questions; sending during setup ends it; thinking line; answer then "Sources" links (`target="_blank"`, `rel="noopener noreferrer"`, name ends "(opens in a new tab)"); each fixed reply; suggestion "Update" saves the merged answers and shows "Saved…", "No thanks" removes it, a failed save keeps the buttons; few left; the limit turns the box off; each problem line, with "Try again" or "Sign in" as the table says; the status line announces the whole reply once. In `message-box.test.tsx`: Enter sends, Shift+Enter doesn't, blank can't be sent, 1,001 characters shows the too-long line and turns Send off, pasting 5,000 characters does the same (Review Focus 5), Send is off while busy.
- [ ] **Step 2: Run and watch them fail.** `pnpm --filter @embr/web exec vitest run src/components/ask`. Expected: FAIL.
- [ ] **Step 3: Build the screen.** Invoke `frontend-design` first. Reuse `Button`, `ANSWER_BUTTON`, the card shadow and radius from `about-you-card.tsx`, `Kicker` where a label is needed; no new colours.
- [ ] **Step 4: Run again.** Expected: PASS. Then `pnpm --filter @embr/web test:coverage` (90% minimum) and `pnpm lint`.

### Task 7: Look at it

**Files:** none in the repo (screenshots go to the session's scratchpad).

- [ ] **Step 1:** Start the database, the API with `EMBR_AI_MODE=fake` and the test page saved (`uv run python -m embr_api.chat.fake_library` in `apps/api`, with `EMBR_AI_MODE=fake`), and the web app.
- [ ] **Step 2:** A throwaway Playwright script in the scratchpad signs in as the test account (like the end-to-end test) and screenshots at 390px and 1280px: guest, question 1, confirm, ready with suggestions, an answer with sources and a suggestion, a fixed reply, AI down and few left (the last two by faking `/v1/chat` with `page.route`).
- [ ] **Step 3:** Compare against Home, Calendar and Profile (same fonts, spacing, radius, shadows), check that the bottom bar's six labels fit on one line, fix, and screenshot again. At least two rounds.

### Task 8: The end-to-end test, docs and every check

**Files:**
- Modify: `apps/web/playwright.config.ts` (the API server's `env`: `EMBR_AI_MODE: "fake"`, `EMBR_DAILY_QUESTION_LIMIT: "1000"` so repeated local runs never hit the limit, `EMBR_LANGFUSE_PROJECT_ID: ""` so tracing is off even if `apps/api/.env` has Langfuse's keys; `reuseExistingServer: false` for the API only, so a running API in real mode is never reused and a test never makes a paid call: locally, stop the API first, Playwright says so if it's running)
- Modify: `apps/web/e2e/global-setup.ts` (after `clerkSetup()`, runs `uv run python -m embr_api.chat.fake_library` in `apps/api` with `EMBR_AI_MODE=fake`; it's safe to repeat)
- Rename: `apps/web/e2e/about-you.spec.ts` to `apps/web/e2e/ask-embr.spec.ts`, keeping its test and adding the chat test after it (same file, so the two tests never change the account's answers at the same time)
- Modify: `docs/testing.md` (the new test files, the new totals, and "stop the API before the end-to-end tests")
- Modify: `docs/ai-informant-design.md` (status line: the chat is built)

- [ ] **Step 1: Write the end-to-end tests:**
  - **Signed in:** delete the answers through the API; open `/ask`; question 1 → "Osteoarthritis (OA)" → Done → Done → confirm "Here's what I'll remember: Osteoarthritis (OA)." → Save → the greeting ends "Ask me anything about living with OA."; axe passes; ask "What helps stiff hands?" (it shares words with the test page, about 0.67 from it); the answer reads "From the guides: Warm water, gentle hand exercises and a jar opener can make stiff hands easier in the morning."; the source "Living with arthritis (test page) · Embr test page" links to `https://example.org/embr-test-guide`; the suggestion "Want me to remember this? Add: Hands and wrists." → Update → "Saved…"; ask "Should I stop taking my pills?" → the medical reply's exact words; axe passes; "New chat" clears it; delete the answers at the end.
  - **Guest on a phone (390 × 844):** the menu's "Ask Embr" link opens the locked page with "Sign in to unlock"; each of the six bottom-bar labels sits on one line and isn't cut off.
- [ ] **Step 2: Run them.** `pnpm test:e2e` (Docker running, API stopped). Expected: all pass (38 + 2).
- [ ] **Step 3: Update the docs** listed above.
- [ ] **Step 4: Every check.** `pnpm check`, then `CI=1 pnpm test:e2e` (the production build), then `pnpm --filter @embr/web build`. Expected: all pass; report the numbers.
- [ ] **Step 5: AGENTS.md.** Show Ryan the exact lines first (test totals; "stop the API before the end-to-end tests"; the menu's Ask item). Change it only after his OK.

## Suggested commits (only when Ryan says "make the commits")

1. `added the chat's rules and wording` (Task 1)
2. `added reading the chat stream` (Task 2)
3. `added the ask embr conversation state` (Task 3)
4. `added ask embr to the menu` (Task 4)
5. `added the first visit questions` (Task 5)
6. `added the ask embr chat screen` (Task 6)
7. `added the ask embr end to end test` (Task 8, with the docs)
8. `added the ask embr page plan` (this plan, `TODO.md`, `DONE.md`)

## Not in this PR

- "New for you" cards (step 2), saving chats, guests chatting, markdown in answers, voice.
- Changing the API. If a bug in it turns up, stop and ask.
