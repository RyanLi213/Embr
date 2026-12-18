import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AskScreen } from "@/components/ask/ask-screen";
import { GuestBanner } from "@/components/check-in/guest-banner";
import { MoveCheckInsCard } from "@/components/check-in/move-check-ins-card";
import { CommunityLink } from "@/components/home/community-link";
import type { CheckIn } from "@/lib/check-in";
import { saveCheckIn } from "@/lib/store-load-check-in";
import { START_LIMIT_SECONDS } from "@/lib/start-watch";
import { clerkStillLoading, fakeClerk, signInAs } from "@/test/clerk";
import { renderInApp } from "@/test/render";

const checkIn = (date: string): CheckIn => ({
  date,
  pain: 2,
  stiffness: 2,
  energy: 4,
  mood: 4,
  overall: 4,
  flare: false,
  note: "",
});

beforeEach(() => {
  localStorage.clear();
});

import { AccountAvatar } from "./account-avatar";
import { CommunityScreen } from "./community-screen";
import { ProfileScreen } from "./profile-screen";

const heading = () => screen.getByRole("heading", { level: 1 });

describe("ProfileScreen", () => {
  it("invites guests to sign in", () => {
    render(<ProfileScreen />);

    expect(heading()).toHaveTextContent("Take Embr with you.");
    expect(screen.getByRole("link", { name: /Sign in to unlock/ })).toHaveAttribute(
      "href",
      "/sign-in",
    );
  });

  it("never shows guests what Ask Embr knows", () => {
    render(<ProfileScreen />);

    expect(screen.queryByText("What Ask Embr knows about you")).not.toBeInTheDocument();
  });

  it("shows signed-in people what Ask Embr knows about them, under their account", async () => {
    signInAs();
    renderInApp(<ProfileScreen />);

    const card = await screen.findByRole("region", { name: "What Ask Embr knows about you" });
    expect(await within(card).findByRole("button", { name: "Add" })).toBeInTheDocument();
  });

  it("shows the signed-in person's name, email and phone", () => {
    signInAs({ fullName: "Alex Example", email: "alex@example.com", phone: "+15550100" });
    renderInApp(<ProfileScreen />);

    expect(heading()).toHaveTextContent("Alex Example");
    expect(screen.getByText("alex@example.com")).toBeInTheDocument();
    expect(screen.getByText("+15550100")).toBeInTheDocument();
    expect(
      screen.getByText("Your check-ins are saved to your account. You’ll see them on any device where you sign in."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Sign in/ })).not.toBeInTheDocument();
  });

  it("leaves out details the person hasn't given, and welcomes them without a name", () => {
    signInAs({ fullName: null, email: "sam@example.com", phone: null });
    renderInApp(<ProfileScreen />);

    expect(heading()).toHaveTextContent("Welcome to Embr");
    expect(screen.queryByText("Phone")).not.toBeInTheDocument();
  });

  it("signs out and goes home", () => {
    signInAs();
    renderInApp(<ProfileScreen />);

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(fakeClerk.signOut).toHaveBeenCalledWith({ redirectUrl: "/" });
  });

  it("waits for Clerk instead of flashing the wrong page", () => {
    clerkStillLoading();
    render(<ProfileScreen />);

    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
  });
});

describe("CommunityScreen", () => {
  it("is locked for guests", () => {
    render(<CommunityScreen />);

    expect(screen.getByTestId("lock")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Sign in to unlock/ })).toBeInTheDocument();
  });

  it("says it's coming soon once signed in, without a lock", () => {
    signInAs();
    render(<CommunityScreen />);

    expect(heading()).toHaveTextContent("You shouldn’t have to do this alone.");
    expect(screen.getByText("Coming soon")).toBeInTheDocument();
    expect(screen.queryByTestId("lock")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Back to home/ })).toHaveAttribute("href", "/");
  });

  it("waits for Clerk instead of flashing the wrong page", () => {
    clerkStillLoading();
    render(<CommunityScreen />);

    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
  });
});

describe("when Clerk never starts", () => {
  it.each([
    { name: "Profile", page: <ProfileScreen /> },
    { name: "Community", page: <CommunityScreen /> },
    { name: "Ask Embr", page: <AskScreen /> },
  ])("$name shows grey shapes, then says so", ({ page }) => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      clerkStillLoading();
      renderInApp(page);
      expect(screen.getByText("Loading")).toBeInTheDocument();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();

      act(() => vi.advanceTimersByTime(START_LIMIT_SECONDS * 1000));

      expect(screen.getByRole("alert")).toHaveTextContent("Couldn’t start Embr");
      expect(screen.getByRole("button", { name: /Try again/ })).toBeInTheDocument();
      expect(screen.queryByText("Loading")).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("GuestBanner", () => {
  it("invites guests to make an account", () => {
    render(<GuestBanner />);

    expect(screen.getByText("Your check-ins are saved on this browser")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create a free account" })).toBeInTheDocument();
  });

  it("tells signed-in people their check-ins are in their account", () => {
    signInAs();
    render(<GuestBanner />);

    expect(screen.getByText("Your check-ins are saved to your account")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("says nothing when Clerk never starts, since nobody knows if they're signed in", () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      clerkStillLoading();
      renderInApp(<GuestBanner />);

      act(() => vi.advanceTimersByTime(START_LIMIT_SECONDS * 1000));

      expect(screen.queryByText("Your check-ins are saved on this browser")).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("asks signed-in people to move check-ins still in this browser, and 'Not now' waits", () => {
    saveCheckIn(checkIn("2026-11-20"));
    saveCheckIn(checkIn("2026-11-21"));
    signInAs();
    render(<GuestBanner />);

    expect(
      screen.getByRole("heading", { name: "2 check-ins from before you signed in are saved in this browser" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Move them/ })).toHaveAttribute("href", "/move-check-ins");

    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    // Back to the plain banner until the next sign-in
    expect(screen.queryByRole("link", { name: /Move them/ })).not.toBeInTheDocument();
    expect(screen.getByText("Your check-ins are saved to your account")).toBeInTheDocument();
  });
});

describe("MoveCheckInsCard", () => {
  it("is only for signed-in people with check-ins in this browser", () => {
    const { rerender } = render(<MoveCheckInsCard />);
    expect(screen.queryByRole("region")).not.toBeInTheDocument();

    saveCheckIn(checkIn("2026-11-20"));
    rerender(<MoveCheckInsCard />);
    // A guest's check-ins belong in their browser: nothing to ask
    expect(screen.queryByRole("region")).not.toBeInTheDocument();

    signInAs();
    rerender(<MoveCheckInsCard />);
    expect(
      screen.getByRole("heading", { name: "1 check-in from before you signed in is saved in this browser" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Move it/ })).toBeInTheDocument();
  });

  it("asks again at the next sign-in after 'Not now'", () => {
    saveCheckIn(checkIn("2026-11-20"));
    signInAs();
    const { unmount } = render(<MoveCheckInsCard />);
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    unmount();

    // The same sign-in: still waiting
    render(<MoveCheckInsCard />);
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    cleanup();

    // A new sign-in gets a new session from Clerk, so it asks again
    localStorage.setItem("embr-move-later", "sess_an_earlier_one");
    render(<MoveCheckInsCard />);
    expect(screen.getByRole("region")).toBeInTheDocument();
  });
});

describe("AccountAvatar", () => {
  it("shows G for guests and the initial once signed in", () => {
    const { rerender } = render(<AccountAvatar />);
    expect(screen.getByRole("link", { name: "Open profile" })).toHaveTextContent("G");

    signInAs({ fullName: "Alex Example" });
    rerender(<AccountAvatar />);
    expect(screen.getByRole("link", { name: "Open profile" })).toHaveTextContent("A");
  });

  it("shows nothing while Clerk starts", () => {
    clerkStillLoading();
    render(<AccountAvatar />);

    expect(screen.getByRole("link", { name: "Open profile" })).toHaveTextContent("");
  });
});

describe("CommunityLink", () => {
  it("asks guests to sign in, and shows signed-in people what's coming", () => {
    const { rerender } = render(<CommunityLink />);
    expect(screen.getByRole("link")).toHaveAttribute("href", "/sign-in");

    signInAs();
    rerender(<CommunityLink />);
    expect(screen.getByRole("link", { name: /See what’s coming/ })).toHaveAttribute(
      "href",
      "/community",
    );
  });
});
