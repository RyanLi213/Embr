import type { Metadata } from "next";
import { Suspense } from "react";

import { CheckInScreen } from "@/components/check-in/check-in-screen";
import { CardOutline } from "@/components/loading/loading-outline";
import { Page } from "@/components/shell/page";

export const metadata: Metadata = { title: "Check in" };

type CheckInPageProps = PageProps<"/check-in">;

/**
 * The daily check-in, for today or (from the calendar) a past day:
 * `/check-in?date=2026-11-20`, and `&change=1` to change its answers.
 */
export default function CheckInPage({ searchParams }: CheckInPageProps) {
  return (
    <Page>
      {/*
       * The address is only known when someone visits, but Next.js builds each
       * page's outline ahead of time. So the outline holds the loading shapes
       * (the same ones the screen shows while loading), and the screen fills in
       * on each visit.
       */}
      <Suspense fallback={<CardOutline />}>
        <CheckInForAddress searchParams={searchParams} />
      </Suspense>
    </Page>
  );
}

/** Reads the day and "change" from the address, then shows that day's check-in */
async function CheckInForAddress({ searchParams }: Pick<CheckInPageProps, "searchParams">) {
  const { date, change } = await searchParams;
  const requestedDate = typeof date === "string" ? date : undefined;
  // A new day starts fresh, instead of keeping the last day's screen
  return <CheckInScreen key={requestedDate ?? "today"} requestedDate={requestedDate} startChanging={change === "1"} />;
}
