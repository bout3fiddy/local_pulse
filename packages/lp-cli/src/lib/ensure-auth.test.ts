/**
 * State-machine tests for `ensureAuthenticatedToken`. Fetch is swapped on
 * `globalThis`, XDG_CONFIG_HOME redirects to a tmpdir, and `exit` is
 * injected so tests capture the intended code rather than terminating
 * the runner. Mirrors the device-flow.test.ts + credentials.test.ts
 * patterns.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import {
  DEVICE_CODE_PATHS,
  DEVICE_TOKEN_ERROR,
} from "@localpulse/api-contracts";

import { parseArgv } from "./argv";
import type { ResolvedEnv } from "./config";
import { ensureAuthenticatedToken, LOCAL_BYPASS_TOKEN } from "./ensure-auth";
import {
  getPendingDevicePath,
  loadPendingDevice,
  savePendingDevice,
  type PendingDevice,
} from "./pending-device";
import { getCredentialsPath, loadStoredCredentials } from "./credentials";

const ORIGINAL_ENV = { ...process.env };
let tempDir: string;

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

beforeEach(async () => {
  tempDir = await mkdtemp(join(tmpdir(), "lp-cli-ensure-auth-"));
  process.env.XDG_CONFIG_HOME = tempDir;
  delete process.env.LP_TOKEN;
  handlers.length = 0;
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const url =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;
    for (const { url: pattern, handler } of handlers) {
      if (url.endsWith(pattern)) {
        return handler(new Request(url));
      }
    }
    throw new Error(`No mock handler for ${url}`);
  }) as typeof fetch;
});

afterEach(async () => {
  process.env = { ...ORIGINAL_ENV };
  globalThis.fetch = realFetch;
  await rm(tempDir, { recursive: true, force: true });
});

function on(path: string, handler: FetchHandler) {
  handlers.push({ url: path, handler });
}

const SITE = "https://localpulse.nl";
const PROD_ENV: ResolvedEnv = { api_url: SITE, auth_optional: false };
const LOCAL_ENV: ResolvedEnv = {
  api_url: "http://localhost:8000",
  auth_optional: true,
};

const ISSUED = {
  device_code: "device-1234567890abcdef1234567890abcdef1234567890abcdef",
  user_code: "ABCD2345",
  verification_uri: "https://localpulse.nl/dev",
  verification_uri_complete: "https://localpulse.nl/dev?user_code=ABCD2345",
  expires_in: 600,
  interval: 1,
};

class ExitCalled extends Error {
  constructor(readonly code: number) {
    super(`exit(${code})`);
  }
}
const throwOnExit = ((code: number) => {
  throw new ExitCalled(code);
}) as (code: number) => never;

class StderrCollector {
  readonly chunks: string[] = [];
  write = (chunk: unknown): boolean => {
    this.chunks.push(String(chunk));
    return true;
  };
  text(): string {
    return this.chunks.join("");
  }
}

const FIXED_NOW_MS = 1_700_000_000_000;
const now = () => FIXED_NOW_MS;

describe("ensureAuthenticatedToken", () => {
  test("returns stored token immediately when one exists", async () => {
    process.env.LP_TOKEN = "lp_cli_existing_token";
    const stderr = new StderrCollector();
    const token = await ensureAuthenticatedToken(PROD_ENV, parseArgv([]), {
      now,
      stdinIsTTY: false,
      stderr: stderr as unknown as NodeJS.WritableStream,
      exit: throwOnExit,
    });
    expect(token).toBe("lp_cli_existing_token");
    expect(handlers.length).toBe(0); // no fetch registered, none consumed
    expect(await loadPendingDevice()).toBeNull();
  });

  test("returns local bypass token when env.auth_optional is true", async () => {
    const stderr = new StderrCollector();
    const token = await ensureAuthenticatedToken(LOCAL_ENV, parseArgv([]), {
      now,
      stdinIsTTY: false,
      stderr: stderr as unknown as NodeJS.WritableStream,
      exit: throwOnExit,
    });
    expect(token).toBe(LOCAL_BYPASS_TOKEN);
    expect(await loadPendingDevice()).toBeNull();
  });

  test("non-TTY, no token, no pending: issues a fresh code, writes pending, prints block, exits 4", async () => {
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, ISSUED));
    const stderr = new StderrCollector();

    let caught: unknown = null;
    try {
      await ensureAuthenticatedToken(PROD_ENV, parseArgv([]), {
        now,
        stdinIsTTY: false,
        stderr: stderr as unknown as NodeJS.WritableStream,
        exit: throwOnExit,
      });
    } catch (error) {
      caught = error;
    }

    expect(caught).toBeInstanceOf(ExitCalled);
    expect((caught as ExitCalled).code).toBe(4);

    const persisted = await loadPendingDevice();
    expect(persisted).not.toBeNull();
    expect(persisted!.device_code).toBe(ISSUED.device_code);
    expect(persisted!.user_code).toBe(ISSUED.user_code);
    expect(persisted!.api_url).toBe(SITE);
    expect(new Date(persisted!.expires_at).getTime()).toBe(
      FIXED_NOW_MS + ISSUED.expires_in * 1000,
    );

    const text = stderr.text();
    expect(text).toContain("DO NOT attempt to work around this");
    expect(text).toContain(ISSUED.verification_uri_complete);
    expect(text).toContain("ABCD-2345");
    expect(text).toContain("Exit code 4");
  });

  test("non-TTY + --json: emits a single pairing_required JSONL frame", async () => {
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, ISSUED));
    const stderr = new StderrCollector();

    try {
      await ensureAuthenticatedToken(PROD_ENV, parseArgv(["--json"]), {
        now,
        stdinIsTTY: false,
        stderr: stderr as unknown as NodeJS.WritableStream,
        exit: throwOnExit,
      });
    } catch (error) {
      expect(error).toBeInstanceOf(ExitCalled);
    }

    const text = stderr.text().trim();
    expect(text.split("\n").length).toBe(1);
    const frame = JSON.parse(text);
    expect(frame).toMatchObject({
      kind: "pairing_required",
      user_code: ISSUED.user_code,
      verification_uri_complete: ISSUED.verification_uri_complete,
      exit_code: 4,
    });
    expect(typeof frame.remedy).toBe("string");
    expect(frame.remedy).toContain("do not fabricate");
  });

  test("non-TTY, pending fresh, authorization_pending: reprints the same block, exits 4, leaves the pending file intact", async () => {
    const existingPending: PendingDevice = {
      ...ISSUED,
      api_url: SITE,
      expires_at: new Date(FIXED_NOW_MS + 60_000).toISOString(),
    };
    await savePendingDevice(existingPending);

    on(DEVICE_CODE_PATHS.TOKEN, () =>
      jsonResponse(400, { error: DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING }),
    );
    const stderr = new StderrCollector();

    try {
      await ensureAuthenticatedToken(PROD_ENV, parseArgv([]), {
        now,
        stdinIsTTY: false,
        stderr: stderr as unknown as NodeJS.WritableStream,
        exit: throwOnExit,
      });
    } catch (error) {
      expect(error).toBeInstanceOf(ExitCalled);
    }

    const still = await loadPendingDevice();
    expect(still).toEqual(existingPending);
    expect(stderr.text()).toContain(ISSUED.verification_uri_complete);
  });

  test("non-TTY, pending fresh, poll succeeds: saves credentials, deletes pending, returns the token", async () => {
    const existingPending: PendingDevice = {
      ...ISSUED,
      api_url: SITE,
      expires_at: new Date(FIXED_NOW_MS + 60_000).toISOString(),
    };
    await savePendingDevice(existingPending);

    on(DEVICE_CODE_PATHS.TOKEN, () =>
      jsonResponse(200, {
        access_token: "lp_cli_paired",
        token_type: "bearer",
      }),
    );
    const stderr = new StderrCollector();

    const token = await ensureAuthenticatedToken(PROD_ENV, parseArgv([]), {
      now,
      stdinIsTTY: false,
      stderr: stderr as unknown as NodeJS.WritableStream,
      exit: throwOnExit,
    });

    expect(token).toBe("lp_cli_paired");
    expect(await loadPendingDevice()).toBeNull();
    const creds = await loadStoredCredentials();
    expect(creds?.token).toBe("lp_cli_paired");
    expect(creds?.api_url).toBe(SITE);
    expect(stderr.text()).toBe("");
  });

  test("non-TTY, pending expired: deletes stale pending, issues a fresh code, exits 4", async () => {
    const stalePending: PendingDevice = {
      ...ISSUED,
      api_url: SITE,
      expires_at: new Date(FIXED_NOW_MS - 60_000).toISOString(),
    };
    await savePendingDevice(stalePending);

    const freshIssued = { ...ISSUED, device_code: "device-fresh", user_code: "ZZZZ9999" };
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, freshIssued));
    const stderr = new StderrCollector();

    try {
      await ensureAuthenticatedToken(PROD_ENV, parseArgv([]), {
        now,
        stdinIsTTY: false,
        stderr: stderr as unknown as NodeJS.WritableStream,
        exit: throwOnExit,
      });
    } catch (error) {
      expect(error).toBeInstanceOf(ExitCalled);
    }

    const rewritten = await loadPendingDevice();
    expect(rewritten?.device_code).toBe("device-fresh");
    expect(rewritten?.user_code).toBe("ZZZZ9999");
  });

  test("non-TTY, pending api_url mismatch: ignores stale pending, reissues against current api_url", async () => {
    const mismatchedPending: PendingDevice = {
      ...ISSUED,
      api_url: "https://other.example.com",
      expires_at: new Date(FIXED_NOW_MS + 60_000).toISOString(),
    };
    await savePendingDevice(mismatchedPending);

    const freshIssued = { ...ISSUED, device_code: "device-new-site" };
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, freshIssued));
    const stderr = new StderrCollector();

    try {
      await ensureAuthenticatedToken(PROD_ENV, parseArgv([]), {
        now,
        stdinIsTTY: false,
        stderr: stderr as unknown as NodeJS.WritableStream,
        exit: throwOnExit,
      });
    } catch (error) {
      expect(error).toBeInstanceOf(ExitCalled);
    }

    const rewritten = await loadPendingDevice();
    expect(rewritten?.device_code).toBe("device-new-site");
    expect(rewritten?.api_url).toBe(SITE);
  });

  test("non-TTY, pending fresh, poll access_denied: deletes pending, reissues, exits 4", async () => {
    const existingPending: PendingDevice = {
      ...ISSUED,
      api_url: SITE,
      expires_at: new Date(FIXED_NOW_MS + 60_000).toISOString(),
    };
    await savePendingDevice(existingPending);

    on(DEVICE_CODE_PATHS.TOKEN, () =>
      jsonResponse(400, { error: DEVICE_TOKEN_ERROR.ACCESS_DENIED }),
    );
    const freshIssued = { ...ISSUED, device_code: "device-after-denial" };
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, freshIssued));
    const stderr = new StderrCollector();

    try {
      await ensureAuthenticatedToken(PROD_ENV, parseArgv([]), {
        now,
        stdinIsTTY: false,
        stderr: stderr as unknown as NodeJS.WritableStream,
        exit: throwOnExit,
      });
    } catch (error) {
      expect(error).toBeInstanceOf(ExitCalled);
    }

    const rewritten = await loadPendingDevice();
    expect(rewritten?.device_code).toBe("device-after-denial");
  });

  test("TTY branch: delegates to loginWithDeviceFlow, saves credentials to the normal path, returns the token", async () => {
    on(DEVICE_CODE_PATHS.CODE, () => jsonResponse(200, ISSUED));
    on(DEVICE_CODE_PATHS.TOKEN, () =>
      jsonResponse(200, {
        access_token: "lp_cli_tty_token",
        token_type: "bearer",
      }),
    );
    const stderr = new StderrCollector();

    const token = await ensureAuthenticatedToken(PROD_ENV, parseArgv([]), {
      now,
      stdinIsTTY: true,
      stderr: stderr as unknown as NodeJS.WritableStream,
      exit: throwOnExit,
    });

    expect(token).toBe("lp_cli_tty_token");
    expect(await loadPendingDevice()).toBeNull(); // TTY branch never uses the split-phase state file
    expect(stderr.text()).toContain("Waiting for approval");
    const creds = await loadStoredCredentials();
    expect(creds?.token).toBe("lp_cli_tty_token");
    expect(getCredentialsPath()).toContain(tempDir);
    expect(getPendingDevicePath()).toContain(tempDir);
  });
});
