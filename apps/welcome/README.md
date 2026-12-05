# Embr welcome page (experiment)

A welcome page that explains what Embr does and where it's going, with
scroll animations. It's kept apart from the web app (`apps/web`) while Ryan
decides whether it becomes the real welcome page. It isn't deployed anywhere.

## Run it

From the repo root:

```bash
pnpm install                         # first time only
pnpm --filter @embr/welcome dev      # http://localhost:3001
```

"Try Embr" opens the web app's check-in at http://localhost:3000/check-in, so
start the web app too (`pnpm --filter @embr/web dev`) to click through. If it
isn't running, the browser shows its "can't connect" page.

If a change to `globals.css` doesn't show up, even after a reload, stop the
dev server (Ctrl+C) and start it again. Tailwind's loader sometimes keeps
serving the old CSS.

## How the motion works

No animation library: Tailwind, plain CSS and one small script.

- `src/app/globals.css` holds every animation. Only movement and fading are
  animated (`transform` and `opacity`, see `docs/design.md`).
- The opening (typing, the rotating line, the glow) and the sliding band are
  CSS only.
- `src/components/motion.tsx` drives the scroll scenes. It measures how far
  you've scrolled through each one and writes it as a CSS variable or a data
  attribute; the CSS decides what moves.
- The page is complete without the script: everything shows in its finished
  state. The script never runs when the device asks for reduced motion.

## Where things are

```
src/
  app/          the page, its layout (fonts) and globals.css (colours, motion)
  components/   one file per section, plus motion.tsx
  lib/          the example content, and where "Try Embr" goes
```
