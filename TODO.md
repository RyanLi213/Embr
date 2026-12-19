# To do

Active tasks only. Finished tasks move to `DONE.md`.

- [ ] Discuss the grand vision with Lisa and Leo
- [ ] Ask the prof about getting access to the Cloudy with a Chance of Pain
  data (Dixon's team, University of Manchester). The raw data can't be
  downloaded; the data handlers must give permission, usually to an academic
  applicant with a research plan, ethics approval and a data use agreement,
  often for academic use only. Options: the prof applies, or we ask the team
  to run our question ("does it predict flares?") on their data. Plan for
  Embr's own data (check-ins plus local weather) either way.

## Milestone 2: screens from the Figma design (agreed 2026-11-18)

Web app only (`apps/web`). Each branch is merged into `main` through a pull
request once CI passes.

- [ ] Swap in the new mascot once the team finishes it (the website artwork is
  a placeholder until then). Then the mascot also shows each check-in answer,
  for example a small flicker for low energy and a big bright flame for high.

## Ask Embr, the AI informant (agreed 2026-12-11)

Design: `docs/ai-informant-design.md` (approved 2026-12-11). Each line is one
pull request.

- [ ] Later: upgrade the retrieval test questions
  (`apps/api/bench/data/retrieval_questions.jsonl`) with the team, who have
  the medical knowledge. The 159 there now were drafted from the pages' own
  words and are fairly basic. Then remake the fixture and floors (steps in
  `docs/benchmark.md`).
- [ ] Decide whether to opt out of Voyage AI using Embr's data to train its
  models (Voyage dashboard, Organization, Terms of Service, slide "Opted In"
  to "Opted Out"; needs the card on file; can't be undone from the
  dashboard). If it stays on, the chat notice must say "Voyage AI may use
  your messages to improve its models." The chat is live since PR #21
- [ ] Benchmark v1's first real runs and their results, in a follow-up pull
  request (decided 2026-12-18): Ryan checks every line of the two test sets,
  adds `EMBR_ANTHROPIC_API_KEY` and `EMBR_VOYAGE_API_KEY` to `apps/api/.env`,
  runs `uv add --group bench fastembed`, then the runs (about $0.55) and his
  30 hand grades (steps in `docs/benchmark.md`)
  - [ ] Later: compare Sonnet 5.5 and Opus 5.5 answering, after topping up
    Anthropic credit (about $5 to $8 a run)
- [ ] Step 2's follow-ups (step 2 merged in PR #23)
  - [ ] Check the daily news job's first good morning run (Cloud Run, Jobs,
    `embr-collect`). Runs fail while Neon's compute allowance is used up
    (reached 2026-12-18), until it resets
  - [ ] Labelling with the Health Sciences teammates, for step 2's and step
    3's scores in one sitting (decided 2026-12-18), in this order:
    1. With Ryan's OK, one local run of both jobs (at most about 55 cents):
       `EMBR_NEWS_AGENT=on uv run python -m embr_api.news.collect`, so the
       agent's finds are on the list too
    2. Label everything with `uv run python -m bench.news_labels` (from Ryan's
       local database; at least 40 items)
    3. Step 2: `uv run python -m bench.news_reading` (about 5 cents), check
       the drafted picks profiles and set `PICK_SHARE_FLOOR` (until then the
       picks test is skipped)
    4. Step 3: `uv run python -m bench.agent_vs_fixed` (free)
    5. Fill in both results in `docs/benchmark.md`
- [ ] Step 3, the agent version of the daily job (LangGraph, in our own Cloud
  Run job, decided 2026-12-18), scored against step 2's job (plan:
  `docs/plans/2026-12-18-ask-embr-agent.md`)
  - [x] Built on `feature/ask-embr-agent` (2026-12-18), off by default. The
    branch also carries the uptime check fix
  - [ ] First real comparison: done with the labelling above (Ryan has about
    $4 of Anthropic credit left, so no real run without his OK)
  - [ ] Decide whether to switch it on online (`news_agent = "on"`, up to 30
    cents more a day)

## Milestone 3: privacy, consent and a smoother site (agreed 2026-11-22)

Starts after sign-in is done.

- [ ] Privacy and consent. Embr is a prototype for now, so sign-in is built
  first, without this.
- [ ] Before the first real user (decided 2026-11-28): row-level security on
  health-data tables (Postgres itself only hands back the signed-in person's
  rows, even if a query forgets to filter), and an audit log of every read of
  health data. Needs a second, weaker database login for the API, while
  migrations keep the owner login (Neon, Secret Manager, Terraform and the
  deploy workflow change).
- [ ] Make moving between pages smooth and optimized. Going to another page,
  like Calendar, feels rigid right now; the site should feel high quality.
  Ideas to look at: page transition animations, showing something straight
  away while a page loads, and loading pages ahead of time.

## Check-in (agreed 2026-11-18, updated 2026-11-22)

Five questions, each on a 5-step scale saved as 1 (lowest) to 5 (highest):
pain, stiffness, energy, mood, and "How was today overall?" Then "Is today a
flare day?" (yes or no) and an optional note (up to 240 characters).

- No answer is picked in advance: Continue stays off until one is tapped.
- Buttons show words, not numbers ("Embr's glow"), lowest to highest:

| Question | Answers |
| --- | --- |
| Pain | Not there · A whisper · Noticeable · Loud · Overwhelming |
| Stiffness | Moving freely · A little tight · Stiff · Very stiff · Locked up |
| Energy | Barely a flicker · Low glow · Steady flame · Burning bright · Fully lit |
| Mood | Heavy · A bit grey · Steady · Light · Glowing |
| Overall | A tough one · Rough edges · Getting by · A good day · A great day |

- Opening the check-in again after finishing shows today's answers, with a
  "Change answers" button.

Day colour on the calendar:

1. Turn each answer into a 1 to 5 "how good" score. Pain and stiffness are
   flipped (6 minus the answer); energy, mood and overall stay as they are.
2. Take a weighted average: overall counts 1.5 times, the other four once each.
3. 3.5 or higher is Good, 2.5 up to 3.5 is Okay, below 2.5 is Hard.
4. A flare day shows as Flare, whatever the score.

## Later

- [ ] Before 2027-02-24, when the Google Cloud free trial ends ($421.31 CAD of
  credits, started 2026-11-25): upgrade to a paid billing account, or Google
  switches the API off (moved out of Milestone 2 on 2026-11-29: an account
  setting, not milestone work). The free monthly allowance still covers Embr
  after that.
- [ ] Maybe switch the API to AWS later (Lambda, then ECS; S3 for files).
  Google Cloud is fine for now. On AWS's Free plan, don't turn on IAM Identity
  Center or AWS Organizations: they end the credits.
- [ ] A personal patterns model (multilevel model), shown to people only as
  their own patterns, never as a flare prediction. Details in `notes.md`
  (2026-11-24). In order:
  1. ~~`feature/sync-check-ins`, so check-ins are in the database~~ (done
     2026-11-29, PR #7)
  2. Ask each person's city (or the first three characters of their postal
     code, not GPS) and match daily weather to their check-ins
  3. Consent that covers using health data and location for the model
     (Milestone 3)
  4. Build and test the model in the background, as research
  5. Phone or watch data (sleep, steps, heart rate), with the mobile app
- [ ] Add more ways to sign in: passkeys, Apple, Microsoft, Facebook and phone
  (SMS), without making the sign-in form crowded. Details in `notes.md`
  (2026-11-23).
- [ ] Build our own authentication to replace Clerk, once Embr has real users.
  Until then, Clerk handles sign-in, and the API keeps its own `users` table
  and a single login-check module, so the swap stays small. It needs (details
  in `notes.md`, 2026-11-22):
  - Basics: db connection, accept data, validation, db talk, hashing, token
    (JWT), cookies, middleware
  - Structure: routing, API routing, MVC, modular, mail handling, env, Postman
    collection and testing, debugging without ChatGPT
  - Standards: Google Auth, OAuth2, OpenID Connect and OpenID standards, JWKS,
    SAML, access token, refresh token
- [ ] Maybe later: limit how many check-ins a guest keeps in the browser, to
  encourage registering (`apps/web/src/lib/store-load-check-in.ts`). Not needed
  for speed or storage (decided 2026-11-22, see `notes.md`), so no limit for
  now.
  - To weigh: a limit means a guest's calendar only shows the days kept, and
    only those move into their account when they sign up.
- [ ] Saved food spots (idea 2026-11-28): people share a reel, YouTube Short or
  TikTok of food they like, and the AI assistant saves the place in Embr.
  People choose what they eat; Embr never says a food is good or bad for
  arthritis.
  - The assistant reads the post's caption or title (apps can't watch the
    video), finds the place with Google's Maps tools for AI (MCP, free), and
    asks "Is this ...?" before saving.
  - Saved straight to Embr's own list, like Instagram's "Added to Spotify".
    Google Maps and Apple Maps don't let other apps add to someone's saved
    places, so "Save to Google Maps" is an extra one-tap link.
  - Each spot shows access details from Google (step-free entrance, seating,
    parking, restroom), with an "easy on a bad day" filter.
  - Maybe: copy someone's Google Maps Starred places into Embr once (Google's
    Data Portability API, read only).
  - Needs the mobile app (to appear in the phone's Share menu; on the web,
    paste the link) and consent (Milestone 3), since places plus health data
    are sensitive.
  - Track: how often the assistant finds the right place on the first try.
- [ ] Maybe later: agent teams (design sketch 2026-11-29, not planned). A
  director agent hands work to specialist agents, each with only its own tools
  and the data it needs. One team for Embr's assistant (news, food spots,
  check-in helper, exercise ideas; LangGraph; after Milestone 3), and one
  Claude Code team to help build Embr (planner, builders, tests, reviewer).

## Guests and accounts (agreed 2026-11-14)

Embr never forces sign-up. The home page welcomes everyone and the core app
works without an account. Guests get a limited version, so signing up is
rewarded, not required.

| | Guest | Signed in |
| --- | --- | --- |
| Check-in and calendar | Saved in this browser only | Saved to the account, synced across phone and computer |
| Personalization | Basic: a short survey | Better over time: survey, check-in history and uploaded medical documents |
| Community and chat | No | Yes |

- Guests see a banner on the check-in and calendar screens: "You're not signed
  in, so your check-ins are saved only in this browser. You'll lose them if you
  clear your browsing data, use a private window, or switch devices. Create a
  free account to keep them safe."
- When a guest signs up, their past check-ins move into the new account, so
  nothing is lost.

## Grand vision (draft, to discuss with Lisa and Leo)

Goal: more than a check-in app, which people barely use. Two things set Embr apart:

1. **Personalized AI informant.** Brings each user only the news, technology and
   products relevant to them (for example, new assistive devices for hands), so
   they know what is out there and worth a look.
2. **Community hub.** People with RA talk to each other, relate and help each
   other cope. Gives people a reason to open the app every day.

Also planned:

- **Voice check-in.** Speak instead of tapping, for sore hands. The AI fills in
  the check-in and the user confirms it.
- **Exercise suggestions.** Personalized to the day's check-in, including nearby
  options such as pools and warm-water classes.
- **Group video calls** about living with arthritis.
- **Paid tier: online advice from licensed professionals** (physios and nurses,
  doctors later through a partner) for people who can't easily reach their
  doctor. Helps between visits; does not replace the rheumatologist.
- **Upload medical documents** (reports, test results, medication lists) to
  personalize the app. The AI reads them and the user confirms the details.
  Used for personalization only, never to interpret results. Top safety and
  privacy priority: encrypted, minimal, deletable, clear consent.
- **No diet advice.**
- **Moderation** of the community: later.
