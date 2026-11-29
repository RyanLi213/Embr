import type { Metadata } from "next";

import { MoveScreen } from "@/components/move/move-screen";
import { Page } from "@/components/shell/page";

export const metadata: Metadata = { title: "Move check-ins" };

/** Moves check-ins saved in this browser before signing in into the account. */
export default function MoveCheckInsPage() {
  return (
    <Page>
      <MoveScreen />
    </Page>
  );
}
