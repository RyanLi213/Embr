"use client";

import { CloudCheck, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { useStartProblem } from "@/lib/start-watch";
import { useAccount } from "@/lib/use-account";

import { MoveCheckInsCard } from "./move-check-ins-card";

/**
 * Tells people where their check-ins live. Guests are invited to make an
 * account. Signed in, they're told it's their account, or asked to move
 * check-ins saved in this browser before they signed in.
 */
export function GuestBanner() {
  const signedIn = useAccount().status === "signed-in";
  // When Embr can't start, we don't know where their check-ins live
  if (useStartProblem()) return null;

  const banner = (
    <div className="flex flex-col gap-3 rounded-[18px] border border-[#d6e1f5] bg-[#f0f5ff] p-4 sm:flex-row sm:items-center md:px-5">
      <span
        aria-hidden
        className="grid size-11 shrink-0 place-items-center rounded-full bg-white text-link"
      >
        {signedIn ? <CloudCheck className="size-6" /> : <ShieldCheck className="size-6" />}
      </span>
      <div className="flex-1">
        <p className="font-extrabold">
          {signedIn ? "Your check-ins are saved to your account" : "Your check-ins are saved on this browser"}
        </p>
        <p className="text-sm leading-[1.45] text-muted-foreground">
          {signedIn
            ? "You’ll see them on any device where you sign in."
            : "You could lose them if you clear browsing data, use a private window, or switch devices."}
        </p>
      </div>
      {!signedIn && (
        <Link href="/sign-in" className="inline-flex min-h-12 items-center font-extrabold text-link">
          Create a free account
        </Link>
      )}
    </div>
  );

  // Signed in with check-ins still in this browser: ask to move them first
  return signedIn ? <MoveCheckInsCard fallback={banner} /> : banner;
}
