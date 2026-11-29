import { describe, expect, it } from "vitest";

import { CheckInsError, isWorthRetrying, problemOf, problemText } from "./problems";

describe("what went wrong", () => {
  it("comes from the error, and anything unexpected counts as on our side", () => {
    expect(problemOf(new CheckInsError("unreachable", "no answer"))).toBe("unreachable");
    expect(problemOf(new CheckInsError("signed-out", "401", 401))).toBe("signed-out");
    expect(problemOf(new Error("a reply in the wrong shape"))).toBe("server");
    expect(problemOf("not even an error")).toBe("server");
  });
});

describe("trying again by itself", () => {
  it("happens when there was no answer, or the server erred", () => {
    expect(isWorthRetrying(new CheckInsError("unreachable", "no answer"))).toBe(true);
    expect(isWorthRetrying(new CheckInsError("server", "500", 500))).toBe(true);
    expect(isWorthRetrying(new CheckInsError("server", "503", 503))).toBe(true);
  });

  it("doesn't happen when asking again would get the same answer", () => {
    expect(isWorthRetrying(new CheckInsError("signed-out", "401", 401))).toBe(false);
    expect(isWorthRetrying(new CheckInsError("server", "404", 404))).toBe(false);
    expect(isWorthRetrying(new CheckInsError("server", "422", 422))).toBe(false);
    expect(isWorthRetrying(new CheckInsError("browser", "storage blocked"))).toBe(false);
    expect(isWorthRetrying(new Error("a reply in the wrong shape"))).toBe(false);
  });
});

describe("the words for each problem", () => {
  it("say what went wrong and what to do", () => {
    expect(problemText("unreachable", "see your check-ins")).toBe(
      "Couldn’t reach Embr. Check your internet connection, then try again.",
    );
    expect(problemText("server", "see your check-ins")).toBe(
      "Something went wrong on our side. Try again in a moment.",
    );
    expect(problemText("browser", "see your check-ins")).toBe(
      "This browser didn’t let Embr save the change. Check that it lets websites save data, then try again.",
    );
  });

  it("finish the sign-in message with what signing in is for", () => {
    expect(problemText("signed-out", "see your check-ins")).toBe(
      "Your sign-in has expired. Sign in again to see your check-ins.",
    );
    expect(problemText("signed-out", "delete it")).toBe("Your sign-in has expired. Sign in again to delete it.");
  });
});
