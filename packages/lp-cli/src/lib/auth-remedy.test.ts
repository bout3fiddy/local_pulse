import { describe, expect, test } from "bun:test";

import {
  buildPairingAwareAuthEnvelope,
  buildPairingRequiredEnvelope,
  buildStaticAuthRemedy,
  pendingIsValid,
  STATIC_AUTH_REMEDY,
} from "./auth-remedy";
import type { PendingDevice } from "./pending-device";

function makePending(overrides: Partial<PendingDevice> = {}): PendingDevice {
  return {
    device_code: "dev-code-123",
    user_code: "ABCDEFGH",
    verification_uri: "https://localpulse.nl/dev",
    verification_uri_complete: "https://localpulse.nl/dev?user_code=ABCDEFGH",
    expires_at: new Date(Date.now() + 5 * 60_000).toISOString(),
    interval: 5,
    api_url: "https://localpulse.nl",
    ...overrides,
  };
}

describe("buildStaticAuthRemedy", () => {
  test("names `auth login --device` and explains the handshake", () => {
    const remedy = buildStaticAuthRemedy();
    expect(remedy).toContain("auth login --device");
    expect(remedy).toContain("verification_uri_complete");
    expect(remedy).toContain("LP_TOKEN");
  });

  test("exported constant matches helper output", () => {
    expect(STATIC_AUTH_REMEDY).toBe(buildStaticAuthRemedy());
  });
});

describe("buildPairingRequiredEnvelope", () => {
  test("produces the shape ensure-auth.ts emits mid-operation", () => {
    const env = buildPairingRequiredEnvelope(makePending());
    expect(env.ok).toBe(false);
    expect(env.kind).toBe("pairing_required");
    expect(env.exit_code).toBe(4);
    expect(env.user_code).toBe("ABCDEFGH");
    expect(env.verification_uri).toBe("https://localpulse.nl/dev");
    expect(env.verification_uri_complete).toContain("user_code=ABCDEFGH");
    expect(env.interval).toBe(5);
    expect(typeof env.message).toBe("string");
    expect(typeof env.remedy).toBe("string");
  });
});

describe("pendingIsValid", () => {
  const apiUrl = "https://localpulse.nl";
  test("returns false for null", () => {
    expect(pendingIsValid(null, apiUrl)).toBe(false);
  });
  test("returns false when api_url mismatches", () => {
    const pending = makePending({ api_url: "http://localhost:8000" });
    expect(pendingIsValid(pending, apiUrl)).toBe(false);
  });
  test("returns false when expired", () => {
    const pending = makePending({
      expires_at: new Date(Date.now() - 1000).toISOString(),
    });
    expect(pendingIsValid(pending, apiUrl)).toBe(false);
  });
  test("returns true for a live pending pairing on the same api_url", () => {
    expect(pendingIsValid(makePending(), apiUrl)).toBe(true);
  });
});

describe("buildPairingAwareAuthEnvelope", () => {
  const apiUrl = "https://localpulse.nl";

  test("emits pairing_required when a valid pending pairing exists", async () => {
    const env = await buildPairingAwareAuthEnvelope(apiUrl, undefined, {
      loader: async () => makePending(),
    });
    expect(env.kind).toBe("pairing_required");
    expect(env.user_code).toBe("ABCDEFGH");
  });

  test("emits auth_failed with the static remedy when no pending pairing", async () => {
    const env = await buildPairingAwareAuthEnvelope(apiUrl, { source: null }, {
      loader: async () => null,
    });
    expect(env.kind).toBe("auth_failed");
    expect(env.exit_code).toBe(2);
    expect(env.remedy).toContain("auth login --device");
    expect(env.api_url).toBe(apiUrl);
    expect(env.source).toBeNull();
  });

  test("ignores pending pairings issued against a different api_url", async () => {
    const env = await buildPairingAwareAuthEnvelope(apiUrl, undefined, {
      loader: async () =>
        makePending({ api_url: "http://localhost:8000" }),
    });
    expect(env.kind).toBe("auth_failed");
  });

  test("drops expired pending pairings", async () => {
    const env = await buildPairingAwareAuthEnvelope(apiUrl, undefined, {
      loader: async () =>
        makePending({ expires_at: new Date(Date.now() - 1000).toISOString() }),
    });
    expect(env.kind).toBe("auth_failed");
  });

  test("merges extras into the auth_failed envelope", async () => {
    const env = await buildPairingAwareAuthEnvelope(
      apiUrl,
      { authenticated: false, reason: "no_token" },
      { loader: async () => null },
    );
    expect(env.authenticated).toBe(false);
    expect(env.reason).toBe("no_token");
  });
});
