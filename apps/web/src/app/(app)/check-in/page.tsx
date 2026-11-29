import type { Metadata } from "next";

import { CheckInScreen } from "@/components/check-in/check-in-screen";
import { Page } from "@/components/shell/page";

export const metadata: Metadata = { title: "Check in" };

/**
 * The daily check-in, for today or (from the calendar) a past day:
 * `/check-in?date=2026-11-20`, and `&change=1` to change its answers.
 */
export default async function CheckInPage({ searchParams }: PageProps<"/check-in">) {
  const { date, change } = await searchParams;
  const requestedDate = typeof date === "string" ? date : undefined;
  return (
    <Page>
      {/* A new day starts fresh, instead of keeping the last day's screen */}
      <CheckInScreen key={requestedDate ?? "today"} requestedDate={requestedDate} startChanging={change === "1"} />
    </Page>
  );
}
