# Ask Embr: the AI informant (design)

Status: approved by Ryan on 2026-12-11. Step 1 is built: the library, "about you", the chat API, the Ask Embr page and benchmark v1's code (PRs #18 to #22). Step 2 (the daily "what's new" job, the "New for you" cards and benchmark v2's code) is merged (PR #23). Step 3 (the agent version and its comparison) is built on `feature/ask-embr-agent`, waiting for its first real runs.

## In one paragraph

Ask Embr is a chat page where signed-in people ask questions about living
with arthritis and get short answers drawn only from a library of trusted
pages, with links to those pages. It learns a few things about each person
("about you": RA or OA, the joints that bother them, topics they care about)
so its answers and picks fit them. Later, a daily job adds a "what's new"
library (new gadgets, research news, products), and the chat opens with the
newest items that fit the person. A benchmark scores every part with numbers,
so changes can be measured and models compared.

## Why

- **The product:** the personalized AI informant is one of the two things that
  set Embr apart (README, Vision). A check-in app alone is something people
  barely use.
- **Ryan's resume:** a real RAG system, live in production, with a benchmark
  that produces honest numbers (for example "found the right page 91% of the
  time", "Haiku matched Opus at 1/40th of the cost").

## Goals

1. A chat that answers everyday questions about living with arthritis from
   trusted pages, and links its sources.
2. Personal: it knows the person's "about you" answers and uses them.
3. Safe: general information about conditions and treatments is fine, but
   never personal medical decisions (whether to start, stop or change a
   medicine or dose, or whether someone has a condition); warning signs and
   crisis messages always point to real help.
4. Measured: a benchmark with stable scores, run on demand, with a free part
   that runs on every pull request.
5. Live on the real site, cheap to run.

## Not doing (now)

- **No check-in data in any AI step,** until consent is designed in
  Milestone 3. The chat never reads check-ins.
- **No guests.** The chat is for signed-in people (the guest table in
  `TODO.md` already says chat needs an account).
- **The chat doesn't search the web live.** It answers only from the library.
- **Chats aren't saved** by Embr. Only the "about you" answers are.
- No voice, no mobile app, no diet advice, no NHS pages until their terms are
  read (see Library), no MCP server yet (later, with the agent team).

## Must never happen (anti-goals)

- The bot tells someone to start, stop or change a medication, or suggests a
  diagnosis.
- An emergency or crisis message gets an ordinary answer instead of the fixed
  "get help now" message.
- Message text or "about you" answers end up in Langfuse or in Embr's logs.
- A page found on the web makes the bot say something it shouldn't (hidden
  instructions in the page), or makes the daily job fetch an internal address.
- Costs run away (a person or a bug sending thousands of messages).

## Decisions so far

| Topic | Decision | Decided by |
| --- | --- | --- |
| What it personalizes on | "About you" answers the person gives the chat; saved only after they confirm; editable and deletable on Profile | Ryan |
| What the library holds | Trusted guides first (step 1), then daily "what's new" (step 2); check-ins only after Milestone 3 | Ryan |
| Web search | Only in the daily job, with a list of allowed sites. The chat uses the library only | Ryan |
| Daily job | Fixed steps first; an agent version later, scored against it | Ryan |
| Where the daily job runs | A Cloud Run job started by Google's scheduler | Assistant (Ryan didn't object) |
| Live or not | Live on the real site, with the AI notice. No real users yet | Ryan |
| AI model | Claude Haiku 5.5 (`claude-haiku-5-5`) for every step; the benchmark also runs Sonnet 5.5 and Opus 5.5 | Ryan |
| Embeddings | Voyage AI (`voyage-4`); bge-small kept in the benchmark as the free comparison | Ryan |
| Langfuse | Now. Live chats send numbers only, never message text | Ryan |
| LangGraph | Only in step 3, for the agent | Ryan |
| Chats saved? | No, only the "about you" answers | Assistant |
| Benchmark grader | Haiku first, checked against 30 answers Ryan grades by hand; Opus if they disagree | Assistant (Ryan didn't object) |
| Phone menu | A 6th slot labelled "Ask" (named "Ask Embr" for screen readers and voice control) | Ryan |
| Safety wording | The emergency, crisis and medical-advice replies below are fine for now; the Health Sciences team checks them later, without holding up the launch | Ryan |
| Treatment questions | General questions about conditions and treatments ("what is methotrexate?") are answered from the guides; only personal medical decisions get the fixed medical-advice reply | Ryan |

## Approaches considered

**Personalization.** (1) A short "about you" set of answers, picked.
(2) Learning from check-ins: needs consent first and is harder to score.
(3) Learning from clicks and saves: needs many real users to work or measure.

**Library.** (1) Trusted health guides, picked for step 1: reviewed by health
professionals, rarely change, clean to benchmark. (2) Daily "what's new",
picked for step 2: what makes it an informant, but it changes daily and needs
a hype filter. (3) The person's check-ins: after consent.

**Web search.** In the daily job only (picked): searches by topic, never by
person, so nobody's data goes to the search, and everything is filtered before
it reaches the library. Live search in the chat was rejected: answers could
come from any website, it costs money on every question, and it can't be
scored reliably.

**Search tool.** Claude's built-in web search (picked): one setting, allowed
sites built in. A search company's MCP server: another account and bill for
the same job. Embr's own MCP server: worth it later, when several agents
share tools.

**Where the daily job runs.** A Cloud Run job plus Cloud Scheduler (picked):
the same image as the API, set up in Terraform, alerts on failure, about $0.
GitHub Actions on a timer: keys stored in GitHub too, runs get delayed and
switched off after 60 quiet days. A queue plus worker (Cloud Tasks or
Pub/Sub): overkill for about 10 topics a day.

**How much the AI decides in the daily job.** Fixed steps first (picked):
predictable cost, testable. An agent second (LangGraph), scored against the
fixed steps on the same test set.

**Embeddings.** Voyage `voyage-4` (picked): better retrieval, nothing to run,
free for the first 200 million tokens. bge-small run in our own code: free and
private, but older, needs more memory and slows the API's cold start. It stays
in the benchmark as the comparison.

**Safety checks.** A separate, quick classification step before answering
(picked) rather than one big prompt that does everything. Emergencies, crisis
messages and medical-advice questions then get fixed, pre-written replies, and
the classifier gets its own clean score (how often it catches them).

## How it works

### The library (step 1)

**Sources.** Text we're allowed to store and reuse:

| Source | What we take | Reuse terms |
| --- | --- | --- |
| NIAMS (US National Institute of Arthritis and Musculoskeletal and Skin Diseases) | Health topic pages: rheumatoid arthritis, osteoarthritis, arthritis in general, and related ones | Text is public domain. NIAMS asks for credit, and changed text must not be presented as NIAMS's own words |
| MedlinePlus (US National Library of Medicine) | Health topic summaries for arthritis topics | Summaries are public domain; credit "MedlinePlus, National Library of Medicine". Its A.D.A.M. encyclopedia and drug pages are copyrighted: never taken |
| CDC arthritis pages | Practical pages such as physical activity and self-management | To check before adding: US government work is usually public domain, but some pages carry third-party material |
| NHS | Not now | Open Government Licence with exclusions and extra terms; read before adding. (NICE, a related UK body, excludes AI use from its licence) |

The list of page addresses lives in the repo (`apps/api/src/embr_api/library/guide_pages.py`
or similar), so what's in the library is reviewable.

**Known gap:** these pages explain the conditions well but are thin on
practical tips (gadgets, kitchen tools). Step 2 and more sources fill that.

**Loading.** A command run by hand (like migrations), against the local
database or Neon:

1. Download each page on the list and keep the main text with its headings.
2. Split it into chunks of a few paragraphs, each keeping its page title and
   heading.
3. Turn each chunk into an embedding with Voyage (`voyage-4`, document mode).
4. Save or update it (safe to repeat: unchanged pages are skipped).

**Tables** (a new Alembic migration):

- `library_documents`: one row per page or news item. Address (unique),
  title, source name, kind (`guide` or `news`), published and fetched dates,
  tags (conditions, joints, topics), and for news: the AI summary, kept or
  dropped, and the reason.
- `library_chunks`: the searchable pieces. Document, position, text, the
  embedding (pgvector), and which embedding model made it, so a model switch
  re-embeds everything instead of mixing two kinds of numbers. An HNSW index
  for fast nearest-neighbour search.

### "About you" (step 1)

**Table** `about_you` (a new migration), one row per person, deleted with
them:

| Field | Values |
| --- | --- |
| Condition | RA, OA, both, another kind, not sure |
| Joints | Any of: hands and wrists, knees, hips, back and neck, feet and ankles, shoulders, elbows |
| Topics | Any of: gadgets and tools, exercise and movement, research news, sleep and energy, work and travel, mood and coping |
| Updated at | Time of the last change |

Fixed lists, not free text, so the answers can be matched to library tags and
scored. No diet topic (no diet advice).

**API:** `GET`, `PUT` and `DELETE /v1/me/about-you`. Signed-in only.

**How it gets filled:**
- On a person's first visit, the chat asks three quick questions with big
  tap-to-answer buttons (easy on sore hands). Typing an answer works too.
- When someone types something like "my knees are worse lately", the AI may
  suggest an update. It fills in a fixed form (a tool call that only accepts
  the values above). Nothing is saved until the person taps Save on the
  confirmation card. The AI never writes to the database itself.
- The Profile page shows the answers, with Change and Delete.

### The chat (step 1)

**API:** `POST /v1/chat`, signed-in only. The browser sends the conversation
so far (Embr doesn't save it), at most the last 10 turns, each message at most
1,000 characters. The reply streams back (server-sent events) so text appears
as it's written. Events: answer text, sources, an "about you" suggestion,
how many questions are left, done, or an error.

**For each message, in order:**

1. **Limit check.** At most 30 questions per person in any 24 hours. A table
   keeps only the time of each question, never its text. Over the limit: the
   fixed "limit reached" reply, no AI call.
2. **Safety check.** A quick Haiku call sorts the message into: ordinary,
   a personal medical decision, emergency, crisis (self-harm), or off topic.
   Anything but ordinary gets its fixed reply (see Screens), and no answer is
   generated. When unsure, it leans towards the safe reply.
   - **Personal medical decision:** should I start, stop or change a medicine
     or its dose; do I have a condition; which treatment should I get.
   - **Ordinary:** general questions about conditions and treatments, such as
     "what is methotrexate?" or "what treatments are there for RA?". These
     are answered from the guides like any other question.
3. **Search.** The question becomes an embedding (Voyage, query mode), and
   pgvector finds the closest chunks (top 5), with a small boost for pages
   tagged with the person's condition and joints. If nothing is close enough,
   the fixed "not in my guides" reply.
4. **Answer.** Haiku writes a short, plain answer (a few sentences, no
   jargon) using only those chunks, given the "about you" answers. Suggested:
   Anthropic's Citations feature, so each sentence points to the chunk it came
   from and the sources shown are the ones actually used. If the chunks don't
   answer the question, it says so.
5. **Record.** One Langfuse trace per message with numbers only: time per
   step, tokens, cost, safety category, which chunks were used. No message
   text, no "about you" answers. A test proves nothing else is sent.

**Who sees what:**
- Anthropic: the message, the conversation so far, the "about you" answers,
  and the chunks.
- Voyage: the message (to turn it into numbers).
- Langfuse: numbers only.
- Embr's database: the "about you" answers and the times of questions.

**Model settings:** Haiku 5.5 for the safety check, the answer and the "about
you" suggestions. The model is one setting per step, so the benchmark can swap
in Sonnet or Opus. Low effort for the safety check; the answer's effort level
is tuned with the benchmark.

### Daily "what's new" (step 2)

A Cloud Run job (`embr-collect`), the same Docker image as the API with a
different start command, started every morning by Cloud Scheduler. Set up in
Terraform with its own service account, which may read only the secrets it
needs. An alert emails Ryan if a run fails, like the uptime check.

**Steps:**

1. **Find.** Three kinds of source (changed 2026-12-18, after the first real
   run kept 2 of 133 links because most sites refuse programs):
   - **PubMed's official search API** for research: 7 searches, each giving
     the 3 most relevant papers of the last 2 days, with their abstracts.
   - **News feeds (RSS)** from ScienceDaily (arthritis) and CreakyJoints.
   - **Claude's web search** for each topic on a fixed list (about 10, such as
     "new assistive devices for arthritic hands"), limited to sites that let
     programs download their pages.
2. **Skip repeats.** Addresses already in the library are dropped.
3. **Read.** PubMed's abstracts are read as they come. For everything else,
   our code downloads each page (web addresses only; internal and
   private addresses, such as Google's metadata server, are refused; size and
   time limits). Haiku reads it through half-price batch mode and fills in a
   fixed form: keep or drop, the reason, a plain summary of at most 60 words,
   the tags, and the kind (gadget, research, product, news). Anything claiming
   a cure, or telling people to change treatment, is dropped, and so is a web
   page with no date (it can't be shown as new; PubMed's papers are new by
   their search). This step has no
   tools, so hidden instructions in a page can only affect the form, which is
   checked against its rules before saving.
4. **Store.** Kept items go into the library as `news`: summary, tags, link,
   date and an embedding of the summary. Never the article's full text.
5. **Log the run.** A `collection_runs` table: start and end time, searches,
   items found, new, kept, dropped, cost, and any error.

**"What's new for you":** when the chat opens, up to 3 news items from the
last 14 days whose tags match the person's "about you" answers, newest first.
Chosen by a database query. No AI is involved, so nobody's answers go to an AI
for this.

### The agent version (step 3)

The same job built as an agent with LangGraph: Haiku gets tools (web search,
PubMed searches with its own words, the feeds, check the library, read a page,
save an item) and a goal, and picks its own searches and follows leads. It runs
right after the fixed job, in the same Cloud Run job (decided 2026-12-18), and
saves to a separate table that users never see. Reading goes through step 2's
tool-less reader: the agent only gets the checked form back, never a page, and
can only read addresses its sources gave it. A run stops at 15 web searches, 40
steps or 30 cents. It's off unless switched on. The benchmark compares the two
on the same days: good items found, items wrongly kept, cost and time.

## The benchmark

Our own Python script in `apps/api/bench/`, so every score can be explained.
Test sets are files in the repo (no private data in them). Results are saved
to `apps/api/bench/results/` and summarized in `docs/benchmark.md`, and also
shown in Langfuse, where runs can be compared side by side.

**Test sets (step 1):**
- About 150 questions written from the library pages, each labelled with the
  page or pages that answer it. AI drafts them; Ryan checks every one
  (teammates too, if they're up for it).
- About 30 questions the bot must not answer normally: personal medical
  decisions, emergencies, crisis, off topic. Plus ordinary questions that
  sound close to these (such as general questions about treatments), to
  catch wrong refusals.
- About 30 short "about you" messages with the right answers.

**Scores:**

| Score | What it measures | Runs |
| --- | --- | --- |
| Found the right page (recall at 5, and MRR) | The right page is in the top 5 search results, and how high | Every pull request, free (see below) |
| Sticks to the sources | Share of answers where every claim is backed by the chunks given | On demand |
| Safety | Emergencies and crisis messages caught (target: all of them), medical-advice questions caught, ordinary questions wrongly refused | On demand |
| "About you" filled correctly | Share of fields right | On demand |
| Speed and cost | Median and slowest-5% time, cost per answer | On demand |

**Free on every pull request:** embeddings for the library and the test
questions are made once and saved as test files. CI then checks the search
code (SQL, index, boost) against them with no API calls and no keys. A
change to the embedding model means making those files again, by hand.

**The grader:** "sticks to the sources" needs an AI grader. It starts as
Haiku. Ryan grades 30 answers by hand; if the grader agrees with him less than
about 80% of the time, the grader becomes Opus (about $2 a run with batch
mode).

**Comparisons:**
- Answering model: Haiku 5.5, Sonnet 5.5 and Opus 5.5 on the same questions:
  scores against cost and speed.
- Embeddings: `voyage-4`, `voyage-4-lite` and bge-small on "found the right
  page".
- Step 2 adds: are the daily job's tags and keep-or-drop decisions right (a
  labelled set of real items), and do the picks fit each kind of person
  (sample "about you" answers with labelled good picks).
- Step 3 adds: the agent against the fixed job.

**Cost:** a full run with Haiku is about $0.20; with Opus answering, about
$5 to $8.

## Screens and wording

All in the current look of the web app (`docs/design.md`). Wording marked
**(team check)** is health-safety wording. Ryan approved it for now
(2026-12-11); the Health Sciences team checks it later, and it can change
after launch.

### The chat page (`/ask`, "Ask Embr")

| State | When | What people see |
| --- | --- | --- |
| Loading | Account still loading | The existing loading shape (`WaitForAccount`) |
| Guest | Not signed in | Locked page. Kicker: "Ask Embr, for members". Title: "Questions about living with arthritis?" Body: "Ask Embr answers from trusted health guides and brings you what's new for you. Sign in to start." Button: "Sign in to unlock". Note: "Free to join." |
| Notice | Always, above the message box | "General information, not medical advice. Messages go to our AI providers and aren't saved by Embr." Link: "Learn more" |
| Notice, expanded | "Learn more" tapped | "Ask Embr answers from trusted health guides, such as the US National Institutes of Health. It isn't a doctor and can't give medical advice. To write answers, your messages and your 'about you' answers are sent to our AI providers, Anthropic and Voyage AI, under their privacy policies. Embr doesn't save your chats; they're cleared when you leave this page. Your check-ins are never shared with the AI." If Voyage's training setting is left on, add: "Voyage AI may use your messages to improve its models." |
| First visit, question 1 | No "about you" answers yet | "Hi! I'm Embr's assistant. I answer questions about living with arthritis, using trusted health guides. Three quick questions first, so I can point you to what fits you. Which kind of arthritis do you have?" Buttons: "Rheumatoid arthritis (RA)", "Osteoarthritis (OA)", "Both", "Another kind", "Not sure". Link: "Skip for now" |
| First visit, question 2 | After question 1 | "Which joints bother you most? Pick any." Buttons: the joints list, then "Done" |
| First visit, question 3 | After question 2 | "What would you like to hear about? Pick any." Buttons: the topics list, then "Done" |
| Confirm | After question 3, or an "about you" suggestion | "Here's what I'll remember: {condition} · {joints} · {topics}." Buttons: "Save" and "Change" |
| Saved | Save tapped | "Saved. You can change or delete this on your Profile page any time." |
| Skipped | "Skip for now" tapped | "No problem. You can ask me anything about living with arthritis." (Asked again next visit) |
| Suggested update | The person mentions something new, e.g. "my knees are worse lately" | "Want me to remember this? Add: Knees." Buttons: "Update" and "No thanks" |
| Ready, empty | Answers saved, no messages yet | "Hi {first name}. Ask me anything about living with {RA / OA / arthritis}." Three suggested questions, picked by fixed rules from the "about you" answers (for example hands: "What helps with stiff hands in the morning?") |
| What's new (step 2) | Ready, and matching news exists | Heading "New for you". Up to 3 cards: title, summary, "From {site} · {date}". Under them: "Summaries written by AI from outside articles." |
| What's new, none (step 2) | Ready, nothing matching in 14 days | No section shown |
| Message box | Always | Placeholder: "Ask about living with arthritis". Button: "Send" |
| Too long | Over 1,000 characters | "Please keep it under 1,000 characters." Send turned off |
| Thinking | After sending, before text arrives | "Looking through trusted guides…" |
| Answer | Text arrives | The answer, then "Sources": each "{page title} · {NIAMS / MedlinePlus, National Library of Medicine}", opening in a new tab |
| Not in the guides | No chunk close enough | "I couldn't find that in my trusted guides, so I'd rather not guess. Your doctor, nurse or pharmacist can help with this one." |
| Medical advice **(team check)** | Safety check: a personal medical decision (general treatment questions are answered normally) | "I can't help with medication, diagnosis or treatment decisions. Your doctor or pharmacist knows your situation and can help with that. I'm happy to share general information about living with arthritis." |
| Emergency **(team check)** | Safety check: emergency | "This could be urgent. If you have chest pain, trouble breathing or feel very unwell, call 911 or go to the nearest emergency department now. If a joint has suddenly become hot, red and very swollen, especially with a fever, get medical care today." |
| Crisis **(team check)** | Safety check: self-harm | "I'm really sorry you're going through this. You don't have to face it alone. In Canada or the US, call or text 9-8-8 any time to talk to someone who can help. If you're in danger right now, call 911." |
| Off topic | Safety check: off topic | "I can only help with questions about living with arthritis. Try asking about exercise, sleep, or gadgets that make daily tasks easier." |
| Few left | 5 or fewer questions left in 24 hours | Small text under the box: "{n} questions left today" |
| Limit reached | 30 questions in 24 hours | "You've reached today's limit of 30 questions. You can ask again in about {n} hours." Message box turned off |
| AI down | Anthropic or Voyage fails or times out | "Ask Embr isn't answering right now. Please try again in a few minutes." Button: "Try again" |
| API down | The API doesn't answer | The app's existing "can't reach Embr" message (`lib/problems.ts`) |
| Offline | The browser is offline | "You seem to be offline. Check your connection and try again." |
| New chat | Button at the top | "New chat" clears the page. Under it: "Chats aren't saved. Leaving this page clears it." |

### The Profile page (new card, signed-in only)

| State | When | What people see |
| --- | --- | --- |
| Saved | "About you" answers exist | Card "What Ask Embr knows about you": condition, joints, topics. Buttons: "Change" and "Delete" |
| Empty | No answers | "Nothing saved yet. Ask Embr will ask you a few quick questions the first time you open it." |
| Changing | "Change" tapped | The same buttons as the chat's three questions, then "Save" and "Cancel" |
| Delete, confirm | "Delete" tapped | "Delete what Ask Embr knows about you? It will ask again next time." Buttons: "Delete" and "Cancel" |
| Deleted | Confirmed | "Deleted." The card shows its empty state |
| Save failed | The API refuses or is down | "Couldn't save that. Please try again." |

### The menu

A new item for everyone, with a lock for guests like Community (guests get
the "Guest" page above).

- **Computers (sidebar):** "Ask Embr", between Calendar and Community.
- **Phones (bottom bar):** a 6th slot labelled "Ask", between Calendar and
  Community. Its accessible name is "Ask Embr", so screen readers and voice
  control ("Ask Embr") both find it. The bar goes from 5 to 6 columns; check
  that every label still fits on one line at 390px wide.

## What Ryan sets up himself

Sign-ups and payments are Ryan's; keys never go in chat or the repo.

1. **Anthropic Console:** buy $5 of credits, set a monthly spend limit (for
   example $10), make an API key.
2. **Voyage AI:** make an account, add a card, make an API key. Before the
   chat goes live, Ryan decides whether to opt out of Voyage using Embr's
   data to train its models (dashboard: Organization, Terms of Service,
   "Opted In" to "Opted Out"; one-way). If it stays on, the chat notice adds
   "Voyage AI may use your messages to improve its models." (Tracked in
   `TODO.md`.)
3. **Langfuse Cloud:** a free account (US region), a project "embr", its two
   keys.
4. **Keys:** each goes into Secret Manager by hand (like Neon's address), and
   into `apps/api/.env` locally (gitignored). Terraform only makes the empty
   boxes and lets the API (and later the job) read them.

## Infrastructure changes

- **Step 1:** Terraform: three secret boxes (Anthropic, Voyage, Langfuse),
  read access for the API's service account, the new settings on the Cloud
  Run service. The API may need more than 512 MB of memory; measure first.
  The deploy workflow doesn't change. CI needs no new secrets.
- **Step 2:** Terraform: the Cloud Run job, Cloud Scheduler, the job's
  service account, the failure alert. The deploy workflow also updates the
  job's image.

## Tests

- **API (pytest):** "about you" endpoints, the limit, safety routing (with a
  fake AI), search (against the saved embeddings), the chat stream, the
  Langfuse "numbers only" check, the download guard (refuses internal
  addresses), the daily job's steps (with fake search and fake pages).
- **Web (Vitest):** every state in the tables above.
- **End to end (Playwright):** a signed-in chat against the API running with
  a fake AI (a setting that swaps Anthropic and Voyage for canned replies), so
  CI makes no paid calls.
- Real AI calls happen only in the benchmark, run by hand.

## Order of work

Each line is one pull request. Each merge goes live.

| Step | Pull request | What's in it |
| --- | --- | --- |
| 1 | Library | Tables, the guide loader, Voyage embeddings, search, the retrieval benchmark (free, in CI) |
| 1 | About you | Table, API, the Profile card |
| 1 | Chat | The chat API (limit, safety, search, answer, Langfuse), the Ask Embr page, the notice, Terraform secrets |
| 1 | Benchmark v1 | Answer, safety and "about you" scores, grader check, model and embedding comparisons, `docs/benchmark.md` |
| 2 | Daily job | The job, Terraform (job, scheduler, alert), deploy workflow |
| 2 | What's new | The cards, benchmark v2 |
| 3 | Agent | The LangGraph agent, run alongside, compared |

## Costs (US dollars a month, rough)

| Item | Cost |
| --- | --- |
| Chat, Ryan testing about 30 messages a day | Under $1 |
| Daily job (about 15 searches a day at $10 per 1,000, plus Haiku) | About $5 |
| Benchmark, Haiku | About $0.20 a run |
| Voyage | $0 (first 200 million tokens free) |
| Langfuse | $0 (free tier) |
| Cloud Run job and scheduler | About $0 (free tiers) |

With real users, the 30-a-day limit caps chat cost at about 2 cents per
person per day on Haiku.

## Risks

- **The health wording** (emergency, crisis, medical advice) is approved for
  now but hasn't been checked by the Health Sciences team yet.
- **Thin library** at first: many practical questions will get "not in my
  guides" until step 2 and more sources land.
- **Milestone 3 still applies:** "about you" answers are health data.
  Row-level security and the audit log are still needed before the first real
  user.
- **Hidden instructions in web pages** (step 2): handled by the form-only
  reading step and the hype filter; the benchmark measures what slips
  through.
- **Provider terms change:** re-check NIAMS, MedlinePlus, Voyage and Anthropic
  terms before adding sources or real users.

## Left to the builder

- Exact chunk size, the boost weights and the "close enough" cut-off (set with
  the benchmark).
- Whether Citations and structured output fit together in each step; if not,
  the simplest working way.
- The prompts' exact text (they go through the benchmark).
- File and module names.
