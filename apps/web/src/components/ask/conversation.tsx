"use client";

import { ExternalLink, RotateCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import type { AboutYou } from "@/lib/about-you";
import { fixedText, type Message, problemLine, type Source, type Suggestion, suggestionText, withSuggestion } from "@/lib/chat";
import { type Problem, problemOf } from "@/lib/problems";
import { type AskEmbr, THINKING } from "@/lib/use-ask-embr";
import { useAboutYouActions } from "@/lib/use-about-you";

import { EmbrSays } from "./embr-says";

export const SAVED_LINE = "Saved. You can change or delete this on your Profile page any time.";

/** The questions and replies so far, newest last. Nothing until the first question. */
export function Conversation({
  chat,
  aboutYou,
  onRetry,
}: {
  chat: AskEmbr;
  aboutYou: AboutYou | null;
  /** "Try again" was tapped */
  onRetry: () => void;
}) {
  if (chat.messages.length === 0 && !chat.busy) return null;
  const newestId = chat.messages.at(-1)?.id;

  return (
    <ol aria-label="Conversation" className="grid gap-5">
      {chat.messages.map((message) => (
        <li key={message.id}>
          <OneMessage
            message={message}
            newest={message.id === newestId}
            aboutYou={aboutYou}
            onRetry={onRetry}
            onDismiss={() => chat.dismiss(message.id)}
          />
        </li>
      ))}
      {chat.busy === "thinking" && (
        <li>
          <EmbrSays mark="motion-safe:animate-pulse">
            <p className="text-muted-foreground">{THINKING}</p>
          </EmbrSays>
        </li>
      )}
    </ol>
  );
}

function OneMessage({
  message,
  newest,
  aboutYou,
  onRetry,
  onDismiss,
}: {
  message: Message;
  newest: boolean;
  aboutYou: AboutYou | null;
  onRetry: () => void;
  onDismiss: () => void;
}) {
  switch (message.kind) {
    case "question":
      return (
        <p className="ml-auto w-fit max-w-[85%] rounded-[22px] rounded-tr-md bg-secondary px-5 py-3.5 text-[17px] leading-[1.55] font-semibold break-words whitespace-pre-line">
          <span className="sr-only">You: </span>
          {message.text}
        </p>
      );
    case "answer":
      return (
        <EmbrSays>
          <p className="break-words whitespace-pre-line">{message.text}</p>
          {message.sources.length > 0 && <Sources sources={message.sources} />}
        </EmbrSays>
      );
    case "fixed":
      return (
        <EmbrSays>
          <p>{fixedText(message.reason, message.retryInHours)}</p>
        </EmbrSays>
      );
    case "suggestion":
      return aboutYou ? (
        <SuggestionPrompt suggestion={message.suggestion} saved={aboutYou} onDismiss={onDismiss} />
      ) : null;
    case "problem":
      return (
        <EmbrSays>
          <p>{problemLine(message.problem)}</p>
          {newest && message.problem === "signed-out" && (
            <Link href="/sign-in" className={buttonVariants({ variant: "outline", size: "xl", className: "mt-4" })}>
              Sign in
            </Link>
          )}
          {newest && message.problem !== "signed-out" && (
            <Button variant="outline" size="xl" className="mt-4" onClick={onRetry}>
              <RotateCw aria-hidden /> Try again
            </Button>
          )}
        </EmbrSays>
      );
  }
}

/** The pages an answer came from, each opening in a new tab */
function Sources({ sources }: { sources: Source[] }) {
  return (
    <div className="mt-4 border-t border-border pt-3">
      <p className="text-sm font-extrabold text-muted-foreground">Sources</p>
      <ul className="mt-1.5 grid gap-1.5">
        {sources.map((source) => (
          <li key={source.url}>
            <a
              href={source.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-start gap-1.5 rounded-sm text-[15px] font-bold text-link underline underline-offset-4 hover:no-underline focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring/40"
            >
              <span>
                {source.title} · {source.source}{" "}
                <span className="sr-only">(opens in a new tab)</span>
              </span>
              <ExternalLink aria-hidden className="mt-1 size-4 shrink-0" />
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** "Want me to remember this?" after an answer: Update saves it, No thanks forgets it */
function SuggestionPrompt({
  suggestion,
  saved,
  onDismiss,
}: {
  suggestion: Suggestion;
  saved: AboutYou;
  onDismiss: () => void;
}) {
  const [step, setStep] = useState<"asking" | "saving" | "saved">("asking");
  const [problem, setProblem] = useState<Problem | null>(null);
  const { save } = useAboutYouActions();

  async function update() {
    setStep("saving");
    setProblem(null);
    try {
      await save(withSuggestion(saved, suggestion));
      setStep("saved");
    } catch (error) {
      setProblem(problemOf(error));
      setStep("asking");
    }
  }

  if (step === "saved") {
    return (
      <EmbrSays>
        <p role="status">{SAVED_LINE}</p>
      </EmbrSays>
    );
  }

  return (
    <EmbrSays>
      <p className="font-bold">{suggestionText(suggestion)}</p>
      {problem && (
        <p role="alert" className="mt-2 font-bold text-destructive">
          {problem === "signed-out"
            ? "Your sign-in has expired. Sign in again to save this."
            : "Couldn’t save that. Please try again."}
        </p>
      )}
      <div className="mt-4 flex flex-col gap-2.5 sm:flex-row">
        <Button size="xl" disabled={step === "saving"} onClick={() => void update()}>
          {step === "saving" ? "Saving…" : "Update"}
        </Button>
        <Button variant="outline" size="xl" disabled={step === "saving"} onClick={onDismiss}>
          No thanks
        </Button>
      </div>
    </EmbrSays>
  );
}
