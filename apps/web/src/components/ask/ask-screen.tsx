"use client";

import { RotateCw } from "lucide-react";

import { WaitForAccount } from "@/components/account/wait-for-account";
import { ComingSoon } from "@/components/coming-soon";
import { Bar, LoadingOutline } from "@/components/loading/loading-outline";
import { Page } from "@/components/shell/page";
import { Button } from "@/components/ui/button";
import { useAboutYou } from "@/lib/use-about-you";
import { useAccount } from "@/lib/use-account";

import { AskChat } from "./ask-chat";

/**
 * The /ask page: grey shapes while Clerk starts, locked for guests, and the
 * chat once what Ask Embr knows about the person has loaded.
 */
export function AskScreen() {
  const account = useAccount();
  const aboutYou = useAboutYou();

  if (account.status === "loading") return <WaitForAccount />;

  if (account.status === "guest") {
    return (
      <ComingSoon
        locked
        eyebrow="Ask Embr, for members"
        title="Questions about living with arthritis?"
        body="Ask Embr answers from trusted health guides and brings you what’s new for you. Sign in to start."
        action={{ href: "/sign-in", label: "Sign in to unlock" }}
        note="Free to join."
      />
    );
  }

  if (aboutYou.status === "loading") {
    return (
      <Page>
        <LoadingOutline label="Loading Ask Embr" className="mx-auto grid max-w-[760px] gap-4">
          <Bar className="h-10 w-48 rounded-xl" />
          <Bar className="h-28 w-4/5 rounded-[22px]" />
          <Bar className="mt-24 h-16 w-full rounded-[22px]" />
        </LoadingOutline>
      </Page>
    );
  }

  if (aboutYou.status === "failed") {
    const signedOut = aboutYou.problem === "signed-out";
    return (
      <Page>
        <div role="alert" className="mx-auto max-w-[760px]">
          <p className="text-lg text-muted-foreground">
            {signedOut
              ? "Your sign-in has expired. Sign in again to use Ask Embr."
              : "Couldn’t load Ask Embr. Please try again."}
          </p>
          {!signedOut && (
            <Button variant="outline" size="xl" className="mt-4" onClick={aboutYou.retry}>
              <RotateCw aria-hidden /> Try again
            </Button>
          )}
        </div>
      </Page>
    );
  }

  return <AskChat aboutYou={aboutYou.aboutYou} />;
}
