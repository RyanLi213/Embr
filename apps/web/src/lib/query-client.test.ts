import { describe, expect, it } from "vitest";

import { CheckInsError } from "./problems";
import { makeQueryClient, tokenFrom } from "./query-client";

/** The rule the app's memory uses to decide whether to load a failed month again by itself */
function retryRule(client = makeQueryClient()) {
  const { retry } = client.getDefaultOptions().queries ?? {};
  if (typeof retry !== "function") throw new Error("Expected a retry rule");
  return (failures: number, error: unknown) => retry(failures, error as Error);
}

describe("loading a failed month again by itself", () => {
  it("tries twice more when there was no answer, or the server erred", () => {
    const retry = retryRule();
    for (const error of [new CheckInsError("unreachable", "no answer"), new CheckInsError("server", "500", 500)]) {
      expect(retry(0, error)).toBe(true);
      expect(retry(1, error)).toBe(true);
      expect(retry(2, error)).toBe(false);
    }
  });

  it("doesn't try again when it would get the same answer, so the message shows straight away", () => {
    const retry = retryRule();
    expect(retry(0, new CheckInsError("signed-out", "401", 401))).toBe(false);
    expect(retry(0, new CheckInsError("server", "404", 404))).toBe(false);
  });

  it("can be turned off, as tests do", () => {
    expect(makeQueryClient({ retry: false }).getDefaultOptions().queries?.retry).toBe(false);
  });
});

describe("Clerk's token", () => {
  it("is handed over while signed in", async () => {
    await expect(tokenFrom({ userId: "user_1", getToken: async () => "token" })).resolves.toBe("token");
  });

  it("counts as an expired sign-in when there isn't one", async () => {
    await expect(tokenFrom({ userId: null, getToken: async () => null })).rejects.toEqual(
      expect.objectContaining({ problem: "signed-out" }),
    );
  });
});
