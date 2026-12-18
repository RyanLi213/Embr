import type { Metadata } from "next";

import { AskScreen } from "@/components/ask/ask-screen";

export const metadata: Metadata = { title: "Ask Embr" };

/** Ask Embr, the chat: for signed-in people, locked for guests. */
export default function AskPage() {
  return <AskScreen />;
}
