import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";

/** "← Back" at the top left of a check-in screen: home, or the calendar for a past day. */
export function BackLink({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className={buttonVariants({ variant: "ghost", size: "xl", className: "-ml-3" })}>
      <ArrowLeft aria-hidden /> Back
    </Link>
  );
}
