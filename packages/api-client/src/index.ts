import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

/** What `/v1/health/ready` answers: whether the API and its database work. Taken from the API's own spec. */
export type HealthResponse = components["schemas"]["HealthResponse"];

/** One saved check-in, as the API sends it back */
export type ApiCheckIn = components["schemas"]["CheckInResponse"];
/** One day's answers, as the API takes them (the day itself goes in the address) */
export type ApiCheckInAnswers = components["schemas"]["CheckInAnswers"];
/** What an import did: the days moved in, and the account's version of days that differed */
export type ApiImportResult = components["schemas"]["CheckInImportResult"];

/** What someone has told Ask Embr about themselves, as the API sends it back */
export type ApiAboutYou = components["schemas"]["AboutYouResponse"];
/** What someone tells Ask Embr about themselves, as the API takes it */
export type ApiAboutYouAnswers = components["schemas"]["AboutYouAnswers"];

/** One "New for you" news card, as the API sends it */
export type ApiNewsCard = components["schemas"]["NewsCard"];

/** The conversation sent to Ask Embr: the turns so far, ending with the person's new question */
export type ApiChatRequest = components["schemas"]["ChatRequest"];
/** One message in an Ask Embr conversation, from the person (`user`) or from Ask Embr */
export type ApiChatTurn = components["schemas"]["ChatTurn"];
/**
 * One event in Ask Embr's streamed reply; `type` says which. `remaining` comes first and
 * `done` last. Written out here because the generated types can't read a stream's events.
 */
export type ApiChatEvent =
  | components["schemas"]["ChatRemaining"]
  | components["schemas"]["ChatFixed"]
  | components["schemas"]["ChatText"]
  | components["schemas"]["ChatSources"]
  | components["schemas"]["ChatSuggestion"]
  | components["schemas"]["ChatError"]
  | components["schemas"]["ChatDone"];

/** Creates a client for the Embr API that knows every endpoint and its data. */
export function createApiClient(baseUrl: string) {
  return createClient<paths>({
    baseUrl,
    // Look up fetch on every call rather than once at startup, so anything that
    // wraps fetch later (test fakes, monitoring tools) is respected.
    fetch: (request) => globalThis.fetch(request),
  });
}
