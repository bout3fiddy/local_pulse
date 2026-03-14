import { afterEach, describe, expect, it } from "bun:test";
import { stat } from "node:fs/promises";

import {
  deleteCredentials,
  getCredentialsPath,
  loadStoredCredentials,
  resolveApiUrl,
  saveCredentials,
} from "./credentials";
import { normalizeApiUrl } from "./api-url";

const ORIGINAL_ENV = { ...process.env };

afterEach(async () => {
  process.env = { ...ORIGINAL_ENV };
  await Bun.file(getCredentialsPath()).delete().catch(() => undefined);
});

describe("credentials", () => {
  it("normalizes api urls", () => {
    expect(normalizeApiUrl("https://localpulse.nl///")).toBe("https://localpulse.nl");
    expect(normalizeApiUrl(undefined)).toBe("https://localpulse.nl");
  });

  it("persists and reloads stored credentials", async () => {
    await saveCredentials({
      api_url: "https://staging.localpulse.nl/",
      token: "lp_cli_11111111-1111-4111-8111-111111111111_secret",
    });

    expect(await loadStoredCredentials()).toEqual({
      api_url: "https://staging.localpulse.nl",
      token: "lp_cli_11111111-1111-4111-8111-111111111111_secret",
    });
  });

  it("writes credentials with owner-only permissions", async () => {
    await saveCredentials({
      api_url: "https://localpulse.nl",
      token: "lp_cli_11111111-1111-4111-8111-111111111111_secret",
    });

    const fileStat = await stat(getCredentialsPath());

    expect(fileStat.mode & 0o777).toBe(0o600);
  });

  it("prefers env api urls over stored credentials", async () => {
    await saveCredentials({
      api_url: "https://staging.localpulse.nl",
      token: "lp_cli_11111111-1111-4111-8111-111111111111_secret",
    });
    process.env.LP_API_URL = "https://localpulse.nl/";

    expect(await resolveApiUrl()).toBe("https://localpulse.nl");
  });

  it("deletes stored credentials", async () => {
    await saveCredentials({
      api_url: "https://localpulse.nl",
      token: "lp_cli_11111111-1111-4111-8111-111111111111_secret",
    });

    expect(await deleteCredentials()).toBe(true);
    expect(await loadStoredCredentials()).toBeNull();
  });

  it("returns false when deleting non-existent credentials", async () => {
    expect(await deleteCredentials()).toBe(false);
  });
});
