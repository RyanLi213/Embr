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

/** Creates a client for the Embr API that knows every endpoint and its data. */
export function createApiClient(baseUrl: string) {
  return createClient<paths>({
    baseUrl,
    // Look up fetch on every call rather than once at startup, so anything that
    // wraps fetch later (test fakes, monitoring tools) is respected.
    fetch: (request) => globalThis.fetch(request),
  });
}
