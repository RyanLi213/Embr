import { ExternalLink } from "lucide-react";

import type { NewsPick } from "@/lib/news-api";

const DAY = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });

/** "2026-12-17" as "Dec 17, 2026" */
function dayOf(published: string): string {
  return DAY.format(new Date(`${published}T00:00:00Z`));
}

/** Only real web addresses become links; anything else (like "javascript:") stays text */
function isWebAddress(url: string): boolean {
  try {
    return ["http:", "https:"].includes(new URL(url).protocol);
  } catch {
    return false;
  }
}

/**
 * The "New for you" cards on the chat's hello: up to 3 recent news items that
 * fit the person's answers, each linking to the article. Nothing at all when
 * there are none.
 */
export function NewForYou({ picks }: { picks: NewsPick[] }) {
  if (picks.length === 0) return null;
  return (
    <section aria-labelledby="new-for-you" className="pl-[42px]">
      <h2 id="new-for-you" className="text-sm font-extrabold text-muted-foreground">
        New for you
      </h2>
      <ul className="mt-2 grid gap-2.5">
        {picks.map((pick) => (
          <li key={pick.url} className="rounded-2xl border-2 border-border bg-card px-4 py-3.5">
            {isWebAddress(pick.url) ? (
              <a
                href={pick.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-start gap-1.5 rounded-sm font-bold text-link underline underline-offset-4 hover:no-underline focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring/40 active:opacity-80"
              >
                <span>
                  {pick.title} <span className="sr-only">(opens in a new tab)</span>
                </span>
                <ExternalLink aria-hidden className="mt-1 size-4 shrink-0" />
              </a>
            ) : (
              <p className="font-bold">{pick.title}</p>
            )}
            <p className="mt-1 text-[15px] leading-[1.6]">{pick.summary}</p>
            <p className="mt-1.5 text-sm text-muted-foreground">
              {pick.published_on ? `From ${pick.site} · ${dayOf(pick.published_on)}` : `From ${pick.site}`}
            </p>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-sm text-muted-foreground">Summaries written by AI from outside articles.</p>
    </section>
  );
}
