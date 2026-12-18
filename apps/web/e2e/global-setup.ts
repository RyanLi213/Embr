import { execFileSync } from "node:child_process";
import path from "node:path";

import { clerkSetup } from "@clerk/testing/playwright";

/**
 * Runs once before all end-to-end tests.
 *
 * Gets a testing token from Clerk, so tests can sign in without Clerk's bot
 * protection stopping them. Reads the Clerk keys from .env.local on your
 * laptop, or from the GitHub secrets in CI.
 *
 * Saves Ask Embr's test page in the database, so the fake AI has something to
 * find and cite. Safe to repeat: it replaces the page each time.
 */
export default async function globalSetup() {
  await clerkSetup();
  execFileSync("uv", ["run", "python", "-m", "embr_api.chat.fake_library"], {
    cwd: path.join(__dirname, "..", "..", "api"),
    env: { ...process.env, EMBR_AI_MODE: "fake" },
    stdio: "inherit",
  });
}
