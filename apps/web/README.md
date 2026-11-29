# Embr web app

The product: the Next.js app people use for the daily check-in, the calendar
and their account. Live at https://embr-lovat.vercel.app. The repo's main
[README](../../README.md) covers the whole project.

## Run it

From the repo root, after `pnpm install`:

```bash
pnpm --filter @embr/web dev    # http://localhost:3000
```

Guests work with nothing else running. Signing in needs Clerk's keys in
`apps/web/.env.local` (gitignored), and saving to an account needs the API
running too (`pnpm --filter @embr/api dev`, see the main README).

## Where things are

```
src/
  app/          pages (Next.js App Router); (app)/ holds the screens inside the app's frame
  components/   screens and pieces, by feature: check-in, calendar, home, move, account…
  lib/          logic with no screens: check-in rules, dates, talking to the API
  test/         test helpers: a fake Clerk, a fake API (MSW) and render helpers
e2e/            end-to-end tests (Playwright)
website/        the public marketing website, a separate static site
```

Two files decide where check-ins come from and go to:
`lib/use-check-ins.ts` (loading: a guest's from the browser, a signed-in
person's from their account) and `lib/use-check-in-actions.ts` (saving and
deleting).

## Check it

```bash
pnpm --filter @embr/web lint
pnpm --filter @embr/web typecheck
pnpm --filter @embr/web test          # unit tests (Vitest)
pnpm --filter @embr/web build         # production build, as Vercel does it
```

End-to-end tests, and every test file explained: [docs/testing.md](../../docs/testing.md).
How it goes live: [docs/deploy.md](../../docs/deploy.md).
