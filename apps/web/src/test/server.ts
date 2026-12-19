import type {
  ApiAboutYou,
  ApiAboutYouAnswers,
  ApiChatEvent,
  ApiCheckIn,
  ApiCheckInAnswers,
  ApiImportResult,
  ApiNewsCard,
  HealthResponse,
} from "@embr/api-client";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

import type { AboutYou } from "@/lib/about-you";
import type { CheckIn } from "@/lib/check-in";

/** The API address the web app uses when NEXT_PUBLIC_API_URL is not set. */
export const API_URL = "http://localhost:8000";

/** A typed healthy answer. If the API's response shape changes, this stops compiling. */
export const healthyResponse: HealthResponse = {
  status: "ok",
  database: "connected",
  environment: "test",
  version: "0.1.0",
};

/** A check-in as the API would send it back. Typed, so it stops compiling if the API changes. */
export function apiCheckIn(checkIn: CheckIn): ApiCheckIn {
  return { ...checkIn, questions_version: 1, updated_at: "2026-11-22T19:00:00Z" };
}

/** Someone's "about you" answers as the API would send them back. Typed, like `apiCheckIn`. */
export function apiAboutYou(aboutYou: AboutYou): ApiAboutYou {
  return { ...aboutYou, updated_at: "2026-12-17T19:00:00Z" };
}

/** A "New for you" card as the API would send it. Typed, like `apiCheckIn`. */
export function apiNewsCard(changes: Partial<ApiNewsCard> = {}): ApiNewsCard {
  return {
    title: "A new jar opener",
    summary: "A jar opener that grips the lid for you, so it takes less hand strength.",
    url: "https://www.arthritis.org/news/jar-opener",
    site: "Arthritis Foundation",
    published_on: "2026-12-17",
    ...changes,
  };
}

/** One event as the API streams it: a `data:` line, then a blank line */
export function sse(event: ApiChatEvent): string {
  return `data: ${JSON.stringify(event)}\n\n`;
}

/** A stream that hands over these pieces one by one, then ends (or breaks, with `breakWith`) */
export function streamOf(pieces: (string | Uint8Array)[], breakWith?: Error): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  let next = 0;
  // One piece per read. A break waits a moment, like a real dropped connection: fetch reads
  // ahead, and breaking straight away would throw away the pieces it hadn't handed over yet
  return new ReadableStream({
    async pull(controller) {
      if (next < pieces.length) {
        const piece = pieces[next++];
        controller.enqueue(typeof piece === "string" ? encoder.encode(piece) : piece);
      } else if (breakWith) {
        await new Promise((resolve) => setTimeout(resolve, 20));
        controller.error(breakWith);
      } else {
        controller.close();
      }
    },
  });
}

/** Ask Embr's streamed reply, as the API sends it */
export function chatReply(events: ApiChatEvent[]): Response {
  return new HttpResponse(streamOf(events.map(sse)), { headers: { "Content-Type": "text/event-stream" } });
}

/**
 * A streamed reply the test hands over event by event: `send` one, then `end()`.
 * Answer a request with `response()`. Lets a test look at the page between events.
 */
export function openChatReply() {
  const encoder = new TextEncoder();
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const stream = new ReadableStream<Uint8Array>({
    start(started) {
      controller = started;
    },
  });
  return {
    response: () => new HttpResponse(stream, { headers: { "Content-Type": "text/event-stream" } }),
    send: (event: ApiChatEvent) => controller.enqueue(encoder.encode(sse(event))),
    end: () => controller.close(),
  };
}

/** A whole answer, as the fake AI would give it */
export const ANSWER_EVENTS: ApiChatEvent[] = [
  { type: "remaining", left: 29 },
  { type: "text", text: "From the guides: " },
  { type: "text", text: "Warm water helps." },
  {
    type: "sources",
    sources: [{ title: "Living with arthritis", source: "NIAMS", url: "https://example.org/guide" }],
  },
  { type: "done" },
];

/** Default fake API answers. Individual tests override them with server.use(...). */
export const handlers = [
  http.get(`${API_URL}/v1/health/ready`, () => HttpResponse.json<HealthResponse>(healthyResponse)),
  // An account with no check-ins yet
  http.get(`${API_URL}/v1/check-ins`, () => HttpResponse.json<ApiCheckIn[]>([])),
  // Saving gives back what was sent
  http.put(`${API_URL}/v1/check-ins/:date`, async ({ params, request }) => {
    const answers = (await request.json()) as ApiCheckInAnswers;
    return HttpResponse.json<ApiCheckIn>({
      ...answers,
      note: answers.note ?? "",
      date: String(params.date),
      updated_at: "2026-11-22T19:00:00Z",
    });
  }),
  http.delete(`${API_URL}/v1/check-ins/:date`, () => new HttpResponse(null, { status: 204 })),
  // Nothing told to Ask Embr yet
  http.get(`${API_URL}/v1/me/about-you`, () => HttpResponse.json<ApiAboutYou | null>(null)),
  // Saving gives back what was sent
  http.put(`${API_URL}/v1/me/about-you`, async ({ request }) => {
    const answers = (await request.json()) as ApiAboutYouAnswers;
    return HttpResponse.json<ApiAboutYou>({ ...answers, updated_at: "2026-12-17T19:00:00Z" });
  }),
  http.delete(`${API_URL}/v1/me/about-you`, () => new HttpResponse(null, { status: 204 })),
  // No news picked for anyone yet
  http.get(`${API_URL}/v1/news/for-you`, () => HttpResponse.json<ApiNewsCard[]>([])),
  // Ask Embr answers every question the same way
  http.post(`${API_URL}/v1/chat`, () => chatReply(ANSWER_EVENTS)),
  // Every day moves in, with no conflicts
  http.post(`${API_URL}/v1/check-ins/import`, async ({ request }) => {
    const { check_ins } = (await request.json()) as { check_ins: { date: string }[] };
    return HttpResponse.json<ApiImportResult>({
      imported: check_ins.map((checkIn) => checkIn.date).sort(),
      conflicts: [],
    });
  }),
];

/** A fake network: intercepts the web app's real fetch calls during tests. */
export const server = setupServer(...handlers);
