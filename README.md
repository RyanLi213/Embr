# Embr

[![CI](https://github.com/RyanLi213/Embr/actions/workflows/ci.yml/badge.svg)](https://github.com/RyanLi213/Embr/actions/workflows/ci.yml)

A daily companion app for people living with arthritis.

Try it: https://embr-lovat.vercel.app (an early prototype; no sign-up needed).

## Why

Hundreds of millions of people live with arthritis, but most of living with it happens at home, between short doctor visits, with little day-to-day support. Embr helps people track how they feel, plan their days around the illness, and get support when they need it.

Rheumatoid arthritis (RA) and osteoarthritis (OA) come first.

## What it does

- **Quick daily check-in:** a few taps to log your pain, stiffness, energy and mood, with big buttons that are easy on sore hands.
- **Calendar:** see your good days, hard days and flare days at a glance. Missed a day? Add it within a week.
- **No account needed:** try it right away. Sign in to keep your check-ins safe and see them on any device.
- **Coming next:** insights from your own patterns, and a one-page summary to bring to doctor visits.

## Vision

Embr aims to be more than a symptom log. Two things set it apart:

- **Personalized AI informant:** brings each person only the news, technology and products relevant to them, such as a new assistive device for sore hands, so they know what is out there and worth a look.
- **Community hub:** people with arthritis talk to each other, relate, and help each other cope.

Also planned:

- **Voice check-in:** speak instead of tapping. The AI fills in the check-in and the person confirms it.
- **Personalized exercise:** suggestions that fit how the person feels today, including nearby options such as pools and warm-water classes.
- **Group video calls** about living with arthritis.
- **Group chats** for texting other people living with arthritis to share advice and support.
- **Medical document upload:** reports and medication lists personalize the app. The person confirms every detail the AI reads.
- **Paid care tier:**
  - Advice from licensed physiotherapists and nurses by chat.
  - 1-on-1 video appointments with doctors through partner clinics.

  Care is offered region by region, because professionals must be licensed where the patient lives. It helps between visits and never replaces a person's own doctor.
 
#### Pitch: The only arthritis app where your daily check-ins make the news and the community personal to you.

## Safety and privacy

- Embr does not diagnose or change treatment.
- Red-flag symptoms always point to emergency services or a doctor.
- The AI answers only from content reviewed by health professionals, and says when it does not know.
- Personal health data is never sold or shared with advertisers.
- Each person can delete all of their data at any time.

## Status

Early development.

- [x] Public website
- [x] Web app and API foundation: Next.js, FastAPI, Postgres, tests and CI
- [x] Accounts, daily check-in and calendar, saved to your account
- [x] Online, with automatic updates
- [ ] Voice check-in
- [ ] AI informant, community and exercise
- [ ] Paid care tier

## Tech stack

| Area | Technology |
| --- | --- |
| Web app | Next.js (React), TypeScript, Tailwind CSS, shadcn/ui, TanStack Query |
| Mobile app (planned) | Expo (React Native) |
| Backend | FastAPI (Python), SQLAlchemy, Alembic |
| Database | PostgreSQL 18 with pgvector (Neon online) |
| Sign-in | Clerk |
| Infrastructure | Docker, Google Cloud Run, Terraform, GitHub Actions, Vercel |
| AI tooling | LangGraph, Langfuse |
| Repo tooling | pnpm workspaces, Turborepo |
| Design | Figma |

## Repo structure

```
apps/
  web/        Next.js web app (the product); website/ inside it is the public website
  api/        FastAPI backend
packages/     shared code (the typed API client)
infra/        Terraform: the API's Google Cloud setup
docs/         how testing and deploying work
```

## Getting started

You need [Node.js](https://nodejs.org) 26, [pnpm](https://pnpm.io), [uv](https://docs.astral.sh/uv/) and [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
# Install dependencies
pnpm install

# Start the local database (Postgres in Docker) and set up its tables
pnpm db:up
pnpm db:migrate

# First time only: create the API's settings file
cp apps/api/.env.example apps/api/.env

# Run the web app at http://localhost:3000
pnpm --filter @embr/web dev

# Run the API at http://localhost:8000 (interactive docs at /docs)
pnpm --filter @embr/api dev

# Run the public website at http://localhost:4173
python -m http.server 4173 --directory apps/web/website

# Check everything CI checks (needs Docker running). Here the end-to-end
# tests use the dev server; CI tests a production build, like this:
pnpm check
CI=1 pnpm test:e2e

# Make a production build
pnpm build
```

What each check and test does, and how to run them one at a time: [docs/testing.md](docs/testing.md).

How Embr runs online, how a change goes live, and how to roll back: [docs/deploy.md](docs/deploy.md).
