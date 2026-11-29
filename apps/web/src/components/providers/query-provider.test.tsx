import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { makeQueryClient } from "@/lib/query-client";
import { resetFakeClerk, signInAs } from "@/test/clerk";

import { ForgetOnSignOut, QueryProvider } from "./query-provider";

describe("ForgetOnSignOut", () => {
  it("empties the memory of loaded check-ins when someone signs out", () => {
    signInAs();
    const client = makeQueryClient();
    client.setQueryData(["check-ins", "user_test", "2026-11"], { "2026-11-22": "Alex's day" });
    // A fresh element each time, so React looks at Clerk again (the fake doesn't announce changes)
    const app = () => (
      <QueryClientProvider client={client}>
        <ForgetOnSignOut />
      </QueryClientProvider>
    );
    const { rerender } = render(app());
    expect(client.getQueryData(["check-ins", "user_test", "2026-11"])).toBeDefined();

    resetFakeClerk(); // signed out
    rerender(app());

    // On a shared computer, the next person can't see them
    expect(client.getQueryData(["check-ins", "user_test", "2026-11"])).toBeUndefined();
  });

  it("keeps the memory while the same person stays signed in", () => {
    signInAs();
    const client = makeQueryClient();
    client.setQueryData(["check-ins", "user_test", "2026-11"], {});
    // A fresh element each time, so React looks at Clerk again (the fake doesn't announce changes)
    const app = () => (
      <QueryClientProvider client={client}>
        <ForgetOnSignOut />
      </QueryClientProvider>
    );
    const { rerender } = render(app());

    rerender(app());

    expect(client.getQueryData(["check-ins", "user_test", "2026-11"])).toBeDefined();
  });
});

describe("QueryProvider", () => {
  it("shows the screens inside it", () => {
    render(
      <QueryProvider>
        <p>A screen</p>
      </QueryProvider>,
    );

    expect(screen.getByText("A screen")).toBeInTheDocument();
  });
});
