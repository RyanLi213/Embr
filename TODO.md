# To do

Active tasks only. Finished tasks move to `DONE.md`.

- [ ] Discuss the grand vision with Lisa and Leo
- [ ] Email the Mount Sinai team behind the wearable RA flare study
  ("Wearable devices detect physiological changes that precede and are
  associated with symptomatic and inflammatory rheumatoid arthritis flares",
  Scientific Reports; preprint PMC12486041) to ask how the research is going
  and whether flare prediction is getting close to being proven, so Embr could
  support it later. One template with a name blank (written 2026-11-23); start
  with the corresponding author listed under "Author information".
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

- [ ] Now (`feature/api-online` merged 2026-11-27): make sign-up easier in Clerk
  by lowering the minimum password length from 15 to 8 characters (decided
  2026-11-27; Ryan wanted 6, but Clerk's lowest allowed minimum is 8). Keep
  the leaked-password check. Change with
  `pnpm dlx clerk@latest config patch --app app_3MUeJ7Uc9zQHcmrnf5sLIL0Dacv`
  (`--dry-run` first).
- [ ] Before 2027-02-24, when the Google Cloud free trial ends ($421.31 CAD of
  credits, started 2026-11-25): upgrade to a paid billing account, or Google
  switches the API off. The free monthly allowance still covers Embr after
  that.
- [ ] `fix/errors-and-health` (branch made 2026-11-29, after the
  sync-check-ins merge put the website live about 5 minutes before the API it
  needed, and every error blamed the person's connection)
  - Errors say what really went wrong: "Couldn't reach Embr. Check your
    internet connection, then try again.", "Something went wrong on our
    side. Try again in a moment." or "Your sign-in has expired. Sign in again
    to see your check-ins." Each keeps its own ending ("Your answers are
    still here").
  - A grey outline while check-ins load instead of a blank area; retry only
    when it can help (no internet or a server error)
  - Remove the "Back to home" button from today's check-in summary (the Back
    link at the top already goes home); past days stay as they are
  - Split `/v1/health` into `/v1/health/live` (always 200) and
    `/v1/health/ready` (503 when the database is down), and remove the old
    route
  - The website waits for the API (decided 2026-11-29, no code): Vercel's
    Deployment Checks hold each production build until GitHub's "Deploy API"
    job passes. If Vercel can't see that job, switch to staged production
    deploys plus `vercel promote` from GitHub Actions (needs a Vercel token).
  - A Google Cloud uptime check on `/ready` every 15 minutes that emails Ryan
    when it fails and when it recovers (about 60% of Neon's free compute; the
    alert rule is about $0.10 US a month)
  - Built and committed 2026-11-29 (488 tests pass). Next: Ryan writes the
    pull request, pushes and merges. After the API deploy: `terraform apply`
    in `infra/` (switches the uptime email on; before the deploy `/ready`
    isn't online, so it would email straight away), then turn on Deployment
    Checks in Vercel (Settings → Deployment Checks → "Deploy API")
- [ ] Calendar month picker (asked 2026-11-28; its own small branch after
  `fix/errors-and-health`): open a list of months and jump straight to one,
  instead of clicking the arrows 8 times to see 8 months ago
- [ ] A nicer screen for first-time visitors (from `notes.md`, 2026-11-22):
  work on the welcome page we already have (`/welcome`)
- [ ] Ryan writes a unit test for `Page` in
  `apps/web/src/components/shell/page.tsx` himself (from `notes.md`,
  2026-11-22): the last uncovered line in the web app, a good first test to
  write
- [ ] Swap in the new mascot once the team finishes it (the website artwork is
  a placeholder until then). Then the mascot also shows each check-in answer,
  for example a small flicker for low energy and a big bright flame for high.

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
