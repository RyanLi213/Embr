import type { ApiChatEvent, ApiChatTurn } from "@embr/api-client";
import { z } from "zod";

import { aboutYouSchema } from "./about-you";
import { api, refused, send, signedIn } from "./api";

/**
 * The one place the website talks to Ask Embr. The reply streams back as
 * server-sent events (`data: {...}` lines), read here one by one, so the
 * answer can show as it's written. Screens go through `use-ask-embr.ts`.
 */

/** The rules for each event, the same as the API's (`apps/api/src/embr_api/schemas/chat.py`) */
export const chatEventSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("remaining"), left: z.number().int() }),
  z.object({
    type: z.literal("fixed"),
    reason: z.enum(["limit", "medical", "emergency", "crisis", "off_topic", "not_in_guides"]),
    retry_in_hours: z.number().int().nullish(),
  }),
  z.object({ type: z.literal("text"), text: z.string() }),
  z.object({
    type: z.literal("sources"),
    sources: z.array(z.object({ title: z.string(), source: z.string(), url: z.string() })),
  }),
  z.object({
    type: z.literal("suggestion"),
    condition: aboutYouSchema.shape.condition.nullable(),
    joints: aboutYouSchema.shape.joints,
    topics: aboutYouSchema.shape.topics,
  }),
  z.object({ type: z.literal("error"), code: z.literal("ai_unavailable") }),
  z.object({ type: z.literal("done") }),
]);

type Same<A, B> = [A] extends [B] ? ([B] extends [A] ? true : false) : false;
/** Stops compiling if the API's events and the rules above ever differ */
export const SAME_AS_API: Same<z.infer<typeof chatEventSchema>, ApiChatEvent> = true;

/** The reply stopped before `done`, or sent something that isn't one of the events */
export class ChatCutOffError extends Error {
  constructor(message: string, options?: { cause: unknown }) {
    super(message, options);
    this.name = "ChatCutOffError";
  }
}

/**
 * Reads server-sent events from a stream and gives each one's data, parsed as
 * JSON. An event ends at a blank line; its `data:` lines are joined; lines
 * starting with `:` are keep-alive comments. Pieces can split anywhere, even
 * inside a character, so text is only read once its line is complete.
 */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<unknown> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let data: string[] = [];
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      // A "\r" at the very end may be the first half of "\r\n", so it waits for the next piece
      const end = buffer.endsWith("\r") ? buffer.length - 1 : buffer.length;
      const lines = buffer.slice(0, end).split(/\r\n|\r|\n/);
      buffer = lines.pop()! + buffer.slice(end);
      for (const line of lines) {
        if (line === "") {
          if (data.length > 0) yield JSON.parse(data.join("\n"));
          data = [];
        } else if (line.startsWith("data:")) {
          data.push(line.slice(5).replace(/^ /, ""));
        }
        // Comments (":") and fields Embr doesn't use ("event:", "id:", "retry:") are skipped
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/**
 * Asks Ask Embr, sending the conversation so far (ending with the new
 * question), and gives each event of the reply as it arrives.
 *
 * Throws `CheckInsError` when the API can't be reached or refuses (like every
 * other call), and `ChatCutOffError` when the reply breaks off before `done`.
 * `signal` stops it (for "New chat", or leaving the page).
 */
export async function* askEmbr(
  token: string,
  turns: ApiChatTurn[],
  signal?: AbortSignal,
): AsyncGenerator<ApiChatEvent> {
  const what = "Asking Ask Embr";
  const { data, response } = await send(what, () =>
    api.POST("/v1/chat", { body: { messages: turns }, parseAs: "stream", signal, ...signedIn(token) }),
  );
  if (!response.ok || !data) throw refused(what, response);

  try {
    for await (const raw of readEvents(data)) {
      const event = chatEventSchema.safeParse(raw);
      if (!event.success) throw new ChatCutOffError("The reply sent something that isn't an event");
      yield event.data;
      if (event.data.type === "done") return;
    }
  } catch (error) {
    if (error instanceof ChatCutOffError) throw error;
    throw new ChatCutOffError("The reply broke off", { cause: error });
  }
  throw new ChatCutOffError("The reply ended without `done`");
}
