import { useAuth } from "@clerk/nextjs";
import { useCallback, useEffect, useRef, useState } from "react";

import { type ChatProblem, fixedText, type Message, problemLine, turnsToSend } from "./chat";
import { askEmbr, ChatCutOffError } from "./chat-api";
import { CheckInsError } from "./problems";
import { tokenFrom } from "./query-client";

/** What the chat page shows while waiting for the first words */
export const THINKING = "Looking through trusted guides…";

export type AskEmbr = {
  /** Everything on the page, in order. Never saved: it's gone when the page closes. */
  messages: Message[];
  /** "thinking" until the first words arrive, "answering" while they do, else null */
  busy: "thinking" | "answering" | null;
  /** Questions left in the next 24 hours, once the API has said */
  left: number | null;
  /** The day's limit was reached: the box turns off until "New chat" */
  limitReached: boolean;
  /**
   * What a screen reader should say: the thinking line while waiting, then the
   * whole reply once it's finished (never each piece as it arrives)
   */
  announcement: string;
  /** Asks a question. Ignored while a reply is still coming. */
  ask: (question: string) => void;
  /** Asks the question that just failed again */
  retry: () => void;
  /** Stops any reply and clears the page */
  newChat: () => void;
  /** Takes one message off the page (an answered suggestion) */
  dismiss: (id: string) => void;
};

let lastId = 0;
function newId(): string {
  lastId += 1;
  return `message-${lastId}`;
}

/** What went wrong, in the chat's terms */
function problemOf(error: unknown): ChatProblem {
  if (error instanceof ChatCutOffError) return "ai";
  if (error instanceof CheckInsError) {
    if (error.problem === "unreachable") return navigator.onLine === false ? "offline" : "unreachable";
    if (error.problem === "signed-out") return "signed-out";
  }
  return "server";
}

/** A conversation with Ask Embr: asking, the reply as it streams in, and what went wrong */
export function useAskEmbr(): AskEmbr {
  const { userId, getToken } = useAuth();
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState<AskEmbr["busy"]>(null);
  const [left, setLeft] = useState<number | null>(null);
  const [announcement, setAnnouncement] = useState("");
  // The reply being read, so a second question waits and "New chat" or leaving can stop it
  const running = useRef<AbortController | null>(null);

  // Leaving the page stops the reply
  useEffect(() => () => running.current?.abort(), []);

  const run = useCallback(
    async (conversation: Message[]) => {
      const controller = new AbortController();
      running.current = controller;
      const stopped = () => controller.signal.aborted;
      setMessages(conversation);
      setBusy("thinking");
      setAnnouncement(THINKING);

      // What this reply put on the page, so a failure can take it all back off
      const added: string[] = [];
      function add(message: Message) {
        added.push(message.id);
        setMessages((current) => [...current, message]);
      }
      const answerId = newId();
      let answer = "";
      let spoken = "";

      try {
        const token = await tokenFrom({ userId, getToken });
        for await (const event of askEmbr(token, turnsToSend(conversation), controller.signal)) {
          if (stopped()) return;
          switch (event.type) {
            case "remaining":
              setLeft(event.left);
              break;
            case "text": {
              const started = answer === "";
              answer += event.text;
              spoken = answer;
              setBusy("answering");
              if (started) add({ id: answerId, kind: "answer", text: answer, sources: [] });
              else {
                const text = answer;
                setMessages((current) =>
                  current.map((message) => (message.id === answerId ? { ...message, text } : message)),
                );
              }
              break;
            }
            case "sources":
              setMessages((current) =>
                current.map((message) =>
                  message.id === answerId ? { ...message, sources: event.sources } : message,
                ),
              );
              break;
            case "fixed": {
              const retryInHours = event.retry_in_hours ?? null;
              setBusy("answering");
              spoken = fixedText(event.reason, retryInHours);
              add({ id: newId(), kind: "fixed", reason: event.reason, retryInHours });
              break;
            }
            case "suggestion": {
              const { condition, joints, topics } = event;
              add({ id: newId(), kind: "suggestion", suggestion: { condition, joints, topics } });
              break;
            }
            case "error":
              throw new ChatCutOffError("Ask Embr couldn't answer");
            case "done":
              break;
          }
        }
        if (!stopped()) setAnnouncement(spoken);
      } catch (error) {
        if (stopped()) return;
        const problem = problemOf(error);
        setMessages((current) => [
          ...current.filter((message) => !added.includes(message.id)),
          { id: newId(), kind: "problem", problem },
        ]);
        setAnnouncement(problemLine(problem));
      } finally {
        if (running.current === controller) {
          running.current = null;
          setBusy(null);
        }
      }
    },
    [userId, getToken],
  );

  const ask = useCallback(
    (question: string) => {
      const text = question.trim();
      if (running.current || !text) return;
      void run([...messages, { id: newId(), kind: "question", text }]);
    },
    [messages, run],
  );

  const retry = useCallback(() => {
    if (running.current || messages.at(-1)?.kind !== "problem") return;
    void run(messages.slice(0, -1));
  }, [messages, run]);

  const newChat = useCallback(() => {
    running.current?.abort();
    running.current = null;
    setMessages([]);
    setBusy(null);
    setAnnouncement("");
  }, []);

  const dismiss = useCallback((id: string) => {
    setMessages((current) => current.filter((message) => message.id !== id));
  }, []);

  const newest = messages.at(-1);
  const limitReached = newest?.kind === "fixed" && newest.reason === "limit";

  return { messages, busy, left, limitReached, announcement, ask, retry, newChat, dismiss };
}
