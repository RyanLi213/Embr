"use client";

import { SendHorizontal } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { isTooLong, leftText } from "@/lib/chat";

type MessageBoxProps = {
  /** Asks the question typed */
  onSend: (question: string) => void;
  /** A reply is still coming: what's typed stays, but can't be sent yet */
  busy: boolean;
  /** The day's limit is reached: the box is turned off */
  disabled: boolean;
  /** Questions left today, once known */
  left: number | null;
  /** So the page can put the cursor back in the box (after "New chat" or "Try again") */
  inputRef?: React.Ref<HTMLTextAreaElement>;
};

/** Where the person types a question. Enter sends; Shift+Enter starts a new line. */
export function MessageBox({ onSend, busy, disabled, left, inputRef }: MessageBoxProps) {
  const [text, setText] = useState("");
  const tooLongId = useId();
  const tooLong = isTooLong(text);
  const canSend = !busy && !disabled && !tooLong && text.trim() !== "";
  const leftLine = leftText(left);

  function send() {
    if (!canSend) return;
    onSend(text);
    setText("");
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <div className="flex items-end gap-2 rounded-[22px] border-2 border-border bg-card p-2 shadow-[0_12px_35px_rgb(118_72_30/0.08)] transition-colors focus-within:border-[#e8b98f] has-[textarea:disabled]:bg-muted">
        <textarea
          ref={inputRef}
          value={text}
          rows={1}
          disabled={disabled}
          aria-label="Your question"
          aria-invalid={tooLong || undefined}
          aria-describedby={tooLong ? tooLongId : undefined}
          placeholder="Ask about living with arthritis"
          className="field-sizing-content max-h-40 min-h-12 flex-1 resize-none bg-transparent px-3 py-3 text-[17px] leading-normal outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            // Enter sends, unless it's finishing a word typed with an input method (like Japanese)
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              send();
            }
          }}
        />
        <Button type="submit" size="xl" disabled={!canSend} className="shrink-0 max-sm:px-4">
          {/* On phones only the arrow shows, leaving the box room; "Send" stays its name */}
          <SendHorizontal aria-hidden /> <span className="max-sm:sr-only">Send</span>
        </Button>
      </div>
      {tooLong && (
        <p id={tooLongId} role="alert" className="mt-2 px-2 font-bold text-destructive">
          Please keep it under 1,000 characters.
        </p>
      )}
      {leftLine && <p className="mt-2 px-2 text-sm font-bold text-muted-foreground">{leftLine}</p>}
    </form>
  );
}
