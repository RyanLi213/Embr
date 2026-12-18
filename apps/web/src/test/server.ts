import type {
  ApiAboutYou,
  ApiAboutYouAnswers,
  ApiCheckIn,
  ApiCheckInAnswers,
  ApiImportResult,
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
