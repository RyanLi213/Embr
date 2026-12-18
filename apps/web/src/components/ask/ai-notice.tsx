"use client";

import { useId, useState } from "react";

/** Above the message box, always: what Ask Embr is, and where messages go. "Learn more" says the rest. */
export function AiNotice() {
  const [open, setOpen] = useState(false);
  const moreId = useId();

  return (
    <div className="px-2 text-sm leading-[1.55] text-muted-foreground">
      <p>
        <span>General information, not medical advice. Messages go to our AI providers and aren’t saved by Embr.</span>{" "}
        <button
          type="button"
          aria-expanded={open}
          aria-controls={moreId}
          className="rounded-sm font-bold text-link underline underline-offset-4 hover:no-underline focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring/40"
          onClick={() => setOpen((shown) => !shown)}
        >
          Learn more
        </button>
      </p>
      {/* Kept short enough to leave the conversation in view on a phone; it scrolls if needed */}
      <p id={moreId} hidden={!open} tabIndex={open ? 0 : -1} className="mt-2 max-h-[20vh] overflow-y-auto rounded-sm focus-visible:outline-3 focus-visible:outline-ring/40">
        Ask Embr answers from trusted health guides, such as the US National Institutes of Health. It isn’t a doctor and
        can’t give medical advice. To write answers, your messages and your ‘about you’ answers are sent to our AI
        providers, Anthropic and Voyage AI, under their privacy policies. Embr doesn’t save your chats; they’re cleared
        when you leave this page. Your check-ins are never shared with the AI. Voyage AI may use your messages to improve
        its models.
      </p>
    </div>
  );
}
