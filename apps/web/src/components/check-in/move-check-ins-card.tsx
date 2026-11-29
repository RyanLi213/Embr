"use client";

import { useAuth } from "@clerk/nextjs";
import { ArrowRight, CloudUpload } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { movedLaterFor, moveLater } from "@/lib/move-later";
import { useAccount } from "@/lib/use-account";
import { useBrowserCheckIns } from "@/lib/use-check-ins";
import { cn } from "@/lib/utils";

/**
 * Shown to someone signed in whose browser still holds check-ins from before
 * they signed in. It asks first, because on a shared computer they might be
 * someone else's.
 */
export function MoveCheckInsCard({
  className,
  fallback = null,
}: {
  className?: string;
  /** What to show instead when there's nothing to ask (or after "Not now") */
  fallback?: React.ReactNode;
}) {
  const signedIn = useAccount().status === "signed-in";
  const browser = useBrowserCheckIns();
  const { sessionId } = useAuth();
  const [laterFor, setLaterFor] = useState(movedLaterFor);

  const count = browser ? Object.keys(browser).length : 0;
  if (!signedIn || count === 0 || (sessionId && laterFor === sessionId)) return fallback;

  const checkIns = count === 1 ? "1 check-in" : `${count} check-ins`;
  return (
    <section
      aria-labelledby="move-heading"
      className={cn(
        "flex flex-col gap-4 rounded-[18px] border border-[#d6e1f5] bg-[#f0f5ff] p-4 md:flex-row md:items-center md:px-5",
        className,
      )}
    >
      <span
        aria-hidden
        className="grid size-11 shrink-0 place-items-center rounded-full bg-white text-link"
      >
        <CloudUpload className="size-6" />
      </span>
      <div className="flex-1">
        <h2 id="move-heading" className="font-extrabold">
          {checkIns} from before you signed in {count === 1 ? "is" : "are"} saved in this browser
        </h2>
        <p className="text-sm leading-[1.45] text-muted-foreground">
          Move {count === 1 ? "it" : "them"} into your account to see {count === 1 ? "it" : "them"}{" "}
          on every device. Only do this if {count === 1 ? "it’s" : "they’re"} yours.
        </p>
      </div>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Link href="/move-check-ins" className={buttonVariants({ size: "xl" })}>
          {count === 1 ? "Move it" : "Move them"} <ArrowRight aria-hidden />
        </Link>
        <Button
          variant="outline"
          size="xl"
          onClick={() => {
            if (!sessionId) return;
            moveLater(sessionId);
            setLaterFor(sessionId);
          }}
        >
          Not now
        </Button>
      </div>
    </section>
  );
}
