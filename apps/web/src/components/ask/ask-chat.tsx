"use client";

import { SquarePen } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Page } from "@/components/shell/page";
import { Button } from "@/components/ui/button";
import type { AboutYou } from "@/lib/about-you";
import { greeting, suggestedQuestions } from "@/lib/chat";
import { useAccount } from "@/lib/use-account";
import { useAskEmbr } from "@/lib/use-ask-embr";
import { useNewsForYou } from "@/lib/use-news-for-you";

import { AiNotice } from "./ai-notice";
import { Conversation, SAVED_LINE } from "./conversation";
import { EmbrSays } from "./embr-says";
import { FirstVisit } from "./first-visit";
import { MessageBox } from "./message-box";
import { NewForYou } from "./new-for-you";

/** Where the chat starts: the first-visit questions, or a hello */
type Start = "questions" | "saved" | "skipped" | "hello";

/**
 * The chat page for a signed-in person: the first-visit questions or a hello
 * with questions to start with, the conversation, and the box at the bottom
 * with the notice above it. Nothing is saved: leaving the page clears it.
 */
export function AskChat({ aboutYou }: { aboutYou: AboutYou | null }) {
  const account = useAccount();
  const name = account.status === "signed-in" ? account.name : null;
  const chat = useAskEmbr();
  const news = useNewsForYou();
  const [start, setStart] = useState<Start>(aboutYou ? "hello" : "questions");
  const box = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const empty = chat.messages.length === 0 && chat.busy === null;

  // A new message, or the reply starting or finishing: bring the bottom into view
  const count = chat.messages.length;
  useEffect(() => {
    if (count === 0) return;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    end.current?.scrollIntoView?.({ block: "end", behavior: still ? "auto" : "smooth" });
  }, [count, chat.busy]);

  function ask(question: string) {
    // Asking straight away skips the first-visit questions (they're asked again next visit)
    if (start === "questions") setStart("hello");
    chat.ask(question);
  }

  function newChat() {
    chat.newChat();
    setStart(aboutYou ? "hello" : "questions");
    box.current?.focus();
  }

  return (
    <Page>
      <div className="mx-auto flex w-full max-w-[760px] flex-col">
        <header>
          <div className="flex items-center justify-between gap-4">
            <h1 className="text-[clamp(30px,4vw,40px)] leading-[1.1] font-extrabold tracking-[-0.03em]">Ask Embr</h1>
            <Button variant="outline" size="xl" onClick={newChat} className="max-sm:px-4">
              <SquarePen aria-hidden /> New chat
            </Button>
          </div>
          <p className="mt-2 text-sm text-muted-foreground sm:text-right">
            Chats aren’t saved. Leaving this page clears it.
          </p>
        </header>

        <div className="mt-8 grid gap-5">
          {start === "questions" && <FirstVisit onDone={setStart} />}
          {start === "saved" && (
            <EmbrSays>
              <p>{SAVED_LINE}</p>
            </EmbrSays>
          )}
          {start === "skipped" ? (
            <EmbrSays>
              <p>No problem. You can ask me anything about living with arthritis.</p>
            </EmbrSays>
          ) : (
            start !== "questions" && (
              <EmbrSays>
                <p>{greeting(name, aboutYou)}</p>
              </EmbrSays>
            )
          )}
          {start !== "questions" && empty && news.status === "ready" && <NewForYou picks={news.picks} />}
          {start !== "questions" && empty && (
            <ul aria-label="Questions to start with" className="grid gap-2.5 pl-[42px] sm:grid-cols-[repeat(auto-fit,minmax(200px,1fr))]">
              {suggestedQuestions(aboutYou).map((question) => (
                <li key={question} className="grid">
                  <button
                    type="button"
                    className="min-h-12 rounded-2xl border-2 border-border bg-card px-4 py-2.5 text-left font-bold transition-colors hover:border-[#e8b98f] hover:bg-accent focus-visible:outline-3 focus-visible:outline-offset-3 focus-visible:outline-ring/40 active:bg-secondary"
                    onClick={() => ask(question)}
                  >
                    {question}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Conversation
            chat={chat}
            aboutYou={aboutYou}
            onRetry={() => {
              chat.retry();
              box.current?.focus();
            }}
          />
        </div>

        {/* Stays at the bottom of the screen, above the phone's menu bar */}
        <div className="sticky bottom-[72px] z-10 mt-8 grid gap-3 bg-background/95 pt-3 pb-3 backdrop-blur-sm md:bottom-0 md:pb-5">
          <AiNotice />
          <MessageBox
            inputRef={box}
            onSend={ask}
            busy={chat.busy !== null}
            disabled={chat.limitReached}
            left={chat.left}
          />
        </div>
        <div ref={end} />
      </div>
      <div data-testid="chat-status" role="status" className="sr-only">
        {chat.announcement}
      </div>
    </Page>
  );
}
