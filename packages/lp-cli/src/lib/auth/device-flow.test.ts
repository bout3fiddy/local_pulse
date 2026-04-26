/**
 * RFC 8628 polling state-machine tests for `loginWithDeviceFlow`.
 *
 * The device-flow client only depends on `fetch` + `saveCredentials`;
 * we mock both via spies on globalThis.fetch + an in-memory credentials
 * store. The synthetic clock + sleep keep the polling loop instantaneous.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import {
  DEVICE_CODE,
  DEVICE_CODE_PATHS,
  DEVICE_TOKEN_ERROR,
} from "@localpulse/api-contracts";

import { loginWithDeviceFlow } from "./device-flow";

// In-memory credentials sink injected via `loginWithDeviceFlow`'s
// `saveCredentials` option. Avoids `mock.module` so credentials.test.ts
// doesn't get poisoned by global mock state.
let lastSavedCredentials: { api_url: string; token: string } | null = null;
const captureCredentials = async (creds: { api_url: string; token: string }) => {
  lastSavedCredentials = creds;
  return "/tmp/test-credentials.json";
};

// --- fetch harness ----------------------------------------------------------
type FetchHandler = (request: Request) => Response | Promise<Response>;
const handlers: Array<{ url: string; handler: FetchHandler }> = [];

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const realFetch = globalThis.fetch;
beforeEach(() => {
  handlers.length = 0;
  lastSavedCredentials = null;
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    for (const { url: pattern, handler } of handlers) {
      if (url.endsWith(pattern)) {
        return handler(new Request(url));
      }
    }
    throw new Error(`No mock handler for ${url}`);
  }) as typeof fetch;
});

afterEach(() => {
  globalThis.fetch = realFetch;
});

function on(path: string, handler: FetchHandler) {
  handlers.push({ url: path, handler });
}

const issued = {
  device_code: "device-1234567890abcdef1234567890abcdef1234567890abcdef",
  user_code: "ABCD2345",
  verification_uri: "https://localpulse.nl/dev",
  verification_uri_complete: "https://localpulse.nl/dev?user_code=ABCD2345",
  expires_in: DEVICE_CODE.EXPIRES_IN_SECONDS,
  interval: DEVICE_CODE.POLL_INTERVAL_SECONDS,
};

const SITE = "https://localpulse.nl";

describe("loginWithDeviceFlow", () => {
  test("polls until success, saves credentials, returns the token", async () => {
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, issued));

    let pollCount = 0;
    on(DEVICE_CODE_PATHS.TOKEN, () => {
      pollCount += 1;
      if (pollCount < 3) {
        return jsonResponse(400, { detail: "Device pairing pending", code: DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING });
      }
      return jsonResponse(200, {
        access_token: "lp_cli_user1_secret",
        token_type: "bearer",
        scope: "settings.cli.write",
      });
    });

    let codeIssuedCount = 0;
    const result = await loginWithDeviceFlow(SITE, {
      onCodeIssued: () => {
        codeIssuedCount += 1;
      },
      sleep: async () => {},
      saveCredentials: captureCredentials,
    });

    expect(codeIssuedCount).toBe(1);
    expect(pollCount).toBe(3);
    expect(result.token).toBe("lp_cli_user1_secret");
    expect(result.api_url).toBe(SITE);
    expect(lastSavedCredentials).toEqual({
      api_url: SITE,
      token: "lp_cli_user1_secret",
    });
  });

  test("handles slow_down by widening the interval (still completes)", async () => {
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, { ...issued, interval: 5 }));

    const intervalsObserved: number[] = [];
    let pollCount = 0;
    on(DEVICE_CODE_PATHS.TOKEN, () => {
      pollCount += 1;
      if (pollCount === 1) return jsonResponse(400, { detail: "Slow down", code: DEVICE_TOKEN_ERROR.SLOW_DOWN });
      if (pollCount === 2) return jsonResponse(400, { detail: "Slow down", code: DEVICE_TOKEN_ERROR.SLOW_DOWN });
      return jsonResponse(200, {
        access_token: "lp_cli_user1_secret",
        token_type: "bearer",
      });
    });

    await loginWithDeviceFlow(SITE, {
      onCodeIssued: () => {},
      sleep: async (ms) => {
        intervalsObserved.push(ms / 1000);
      },
      saveCredentials: captureCredentials,
    });

    // First wait at the issued interval, then bumped twice on slow_down.
    expect(intervalsObserved[0]).toBe(5);
    expect(intervalsObserved[1]).toBeGreaterThan(intervalsObserved[0]!);
    expect(intervalsObserved[2]).toBeGreaterThan(intervalsObserved[1]!);
  });

  test("backoff is capped at MAX_POLL_BACKOFF_SECONDS", async () => {
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, { ...issued, interval: 5 }));
    let pollCount = 0;
    on(DEVICE_CODE_PATHS.TOKEN, () => {
      pollCount += 1;
      if (pollCount < 20) {
        return jsonResponse(400, { detail: "Slow down", code: DEVICE_TOKEN_ERROR.SLOW_DOWN });
      }
      return jsonResponse(200, {
        access_token: "lp_cli_user1_secret",
        token_type: "bearer",
      });
    });

    const sleeps: number[] = [];
    await loginWithDeviceFlow(SITE, {
      onCodeIssued: () => {},
      sleep: async (ms) => {
        sleeps.push(ms / 1000);
      },
      saveCredentials: captureCredentials,
    });

    expect(Math.max(...sleeps)).toBeLessThanOrEqual(
      DEVICE_CODE.MAX_POLL_BACKOFF_SECONDS,
    );
  });

  test("throws on access_denied", async () => {
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, issued));
    on(DEVICE_CODE_PATHS.TOKEN, () =>
      jsonResponse(400, { detail: "Pairing denied", code: DEVICE_TOKEN_ERROR.ACCESS_DENIED }),
    );

    await expect(
      loginWithDeviceFlow(SITE, {
        onCodeIssued: () => {},
        sleep: async () => {},
        saveCredentials: captureCredentials,
      }),
    ).rejects.toThrow(/denied/i);
  });

  test("throws on expired_token", async () => {
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, issued));
    on(DEVICE_CODE_PATHS.TOKEN, () =>
      jsonResponse(400, { detail: "Pairing expired", code: DEVICE_TOKEN_ERROR.EXPIRED_TOKEN }),
    );

    await expect(
      loginWithDeviceFlow(SITE, {
        onCodeIssued: () => {},
        sleep: async () => {},
        saveCredentials: captureCredentials,
      }),
    ).rejects.toThrow(/expired/i);
  });

  test("surfaces the backend's `detail` body on non-RFC token failures (e.g. CliTokenAdminError)", async () => {
    // Backend `errorResponse` in routes/auth-device.ts maps
    // `CliTokenAdminError` to `{ detail: "Maximum active CLI tokens reached..." }`.
    // Without `extractApiErrorMessage` the CLI would fall back to the
    // opaque "Device pairing failed (409)" message.
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, issued));
    on(DEVICE_CODE_PATHS.TOKEN, () =>
      jsonResponse(409, {
        detail: "Maximum active CLI tokens reached for this user",
      }),
    );

    await expect(
      loginWithDeviceFlow(SITE, {
        onCodeIssued: () => {},
        sleep: async () => {},
        saveCredentials: captureCredentials,
      }),
    ).rejects.toThrow(/Maximum active CLI tokens/);
  });

  test("throws when the issuer returns a malformed response", async () => {
    on(DEVICE_CODE_PATHS.CODE, () =>
      jsonResponse(200, { device_code: "x" /* missing required fields */ }),
    );

    await expect(
      loginWithDeviceFlow(SITE, {
        onCodeIssued: () => {},
        sleep: async () => {},
        saveCredentials: captureCredentials,
      }),
    ).rejects.toThrow(/RFC 8628 shape/);
  });

  test("times out cleanly when the synthetic clock passes the TTL", async () => {
    on(DEVICE_CODE_PATHS.CODE, () =>
      jsonResponse(200, { ...issued, expires_in: 1, interval: 1 }),
    );
    on(DEVICE_CODE_PATHS.TOKEN, () =>
      jsonResponse(400, { detail: "Device pairing pending", code: DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING }),
    );

    let now = 0;
    await expect(
      loginWithDeviceFlow(SITE, {
        onCodeIssued: () => {},
        // Advance past the expires_in window before the first sleep yields.
        sleep: async () => {
          now += 5_000;
        },
        now: () => now,
        saveCredentials: captureCredentials,
      }),
    ).rejects.toThrow(/expired/i);
  });

  test("is shaped against the wire-contract constants — no parallel literals", () => {
    // If the api-contracts constants drift, the device-flow client uses
    // them directly so the tests above (and the live calls) all change in
    // lockstep. This is the structural guard.
    expect(DEVICE_CODE_PATHS.CODE).toBe("/api/auth/device/code");
    expect(DEVICE_CODE_PATHS.TOKEN).toBe("/api/auth/device/token");
    expect(DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING).toBe("authorization_pending");
  });
});
