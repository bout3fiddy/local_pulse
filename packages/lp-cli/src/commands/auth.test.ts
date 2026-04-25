import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { access } from "node:fs/promises";

import { parseArgv } from "../lib/runtime";
import { saveCredentials } from "../lib/credentials";
import {
  getPendingDevicePath,
  loadPendingDevice,
  savePendingDevice,
  type PendingDevice,
} from "../lib/pending-device";
import {
  captureStderr,
  captureStdout,
  setupTempXdgHome,
  type TempXdgHome,
} from "../lib/test-fixtures";
import { runAuth } from "./auth";

let xdg: TempXdgHome;
const ORIGINAL_ENV = { ...process.env };

beforeEach(async () => {
  xdg = await setupTempXdgHome("lp-cli-auth-logout-");
  delete process.env.LP_TOKEN;
});

afterEach(async () => {
  process.env = { ...ORIGINAL_ENV };
  await xdg.cleanup();
});

const PENDING: PendingDevice = {
  device_code: "device-1234567890abcdef1234567890abcdef1234567890abcdef",
  user_code: "ABCD2345",
  verification_uri: "https://localpulse.nl/dev",
  verification_uri_complete: "https://localpulse.nl/dev?user_code=ABCD2345",
  expires_at: new Date(Date.now() + 300_000).toISOString(),
  interval: 5,
  api_url: "https://localpulse.nl",
};

describe("auth logout clears pending device state", () => {
  // Regression (Codex P2 on PR #127): `auth logout` used to only remove
  // credentials, leaving pending-device.json on disk. A later non-TTY
  // command would auto-resume that pairing — if the operator approved it
  // between logout and rerun, the CLI would silently re-authenticate even
  // though the operator's explicit intent was to log out. Treat explicit
  // logout as an invalidation signal for any in-flight pairing too.
  test("deletes pending-device.json when the operator logs out", async () => {
    await saveCredentials({ api_url: "https://localpulse.nl", token: "lp_cli_x" });
    await savePendingDevice(PENDING);
    expect(await loadPendingDevice()).not.toBeNull();

    await runAuth(parseArgv(["logout"]), {
      api_url: "https://localpulse.nl",
      auth_optional: false,
    });

    expect(await loadPendingDevice()).toBeNull();
    await expect(access(getPendingDevicePath())).rejects.toThrow();
  });

  test("is idempotent when no pending file exists", async () => {
    await saveCredentials({ api_url: "https://localpulse.nl", token: "lp_cli_x" });
    await runAuth(parseArgv(["logout"]), {
      api_url: "https://localpulse.nl",
      auth_optional: false,
    });
    expect(await loadPendingDevice()).toBeNull();
  });
});

describe("auth status --json", () => {
  const previousExitCode = { value: process.exitCode };

  beforeEach(() => {
    previousExitCode.value = process.exitCode;
    process.exitCode = 0;
  });
  afterEach(() => {
    process.exitCode = previousExitCode.value;
  });

  test("no token + no pending → auth_required envelope with fix_auth next_action", async () => {
    const captured = captureStdout();
    try {
      await runAuth(parseArgv(["status", "--json"]), {
        api_url: "https://localpulse.nl",
        auth_optional: false,
      });
    } finally {
      captured.restore();
    }
    const line = captured.chunks.join("").trimEnd();
    const parsed = JSON.parse(line) as Record<string, unknown>;
    expect(parsed.status).toBe("failure");
    expect(parsed.code).toBe("auth_required");
    expect(parsed.exit_code).toBe(2);
    expect(parsed.authenticated).toBe(false);
    expect(parsed.reason).toBe("no_token");
    expect(parsed.api_url).toBe("https://localpulse.nl");
    expect(parsed.next_action).toEqual({
      action: "fix_auth",
      command: "auth login --device",
    });
    expect(process.exitCode).toBe(2);
  });

  test("no token + valid pending pairing → auth_device_pairing_required envelope", async () => {
    await savePendingDevice(PENDING);
    const captured = captureStdout();
    try {
      await runAuth(parseArgv(["status", "--json"]), {
        api_url: "https://localpulse.nl",
        auth_optional: false,
      });
    } finally {
      captured.restore();
    }
    const parsed = JSON.parse(captured.chunks.join("").trimEnd()) as Record<string, unknown>;
    expect(parsed.status).toBe("failure");
    expect(parsed.code).toBe("auth_device_pairing_required");
    expect(parsed.exit_code).toBe(4);
    expect(parsed.user_code).toBe(PENDING.user_code);
    expect(parsed.verification_uri_complete).toBe(PENDING.verification_uri_complete);
    expect((parsed.next_action as Record<string, unknown>).action).toBe("pair_device");
    expect(process.exitCode).toBe(4);
  });

  test("no token + pending issued for a different api_url → auth_required (pairing is stale)", async () => {
    await savePendingDevice({ ...PENDING, api_url: "http://localhost:8000" });
    const captured = captureStdout();
    try {
      await runAuth(parseArgv(["status", "--json"]), {
        api_url: "https://localpulse.nl",
        auth_optional: false,
      });
    } finally {
      captured.restore();
    }
    const parsed = JSON.parse(captured.chunks.join("").trimEnd()) as Record<string, unknown>;
    expect(parsed.code).toBe("auth_required");
  });

  test("human-mode pairing_required block keeps blank-line separators", async () => {
    // Regression (Bugbot on PR #137): `formatHumanPairingStatusBlock`
    // used `.filter(Boolean)` on an array that intentionally held empty
    // strings as paragraph separators, collapsing the block into one
    // run-on line. The URL, instructions, and API line now must stay
    // separated by blank lines so a human reader can parse them.
    await savePendingDevice(PENDING);
    const captured = captureStderr();
    try {
      await runAuth(parseArgv(["status"]), {
        api_url: "https://localpulse.nl",
        auth_optional: false,
      });
    } finally {
      captured.restore();
    }
    const text = captured.chunks.join("");
    // Paragraph above the URL.
    expect(text).toContain(
      "\nLocal Pulse CLI has a pending pairing that the human still needs to approve.\n\n",
    );
    // URL line followed by the optional user-code line and a blank separator.
    expect(text).toContain(
      `  Open ${PENDING.verification_uri_complete}\n  (the URL already carries code ${PENDING.user_code})\n\n`,
    );
    // Rerun instruction directly preceding the API line.
    expect(text).toContain(
      "Rerun the original command once approval happens. The CLI resumes from the pending pairing automatically.\n  API: https://localpulse.nl\n",
    );
  });

  test("auth_optional (local dev) → auth_anonymous success envelope", async () => {
    const captured = captureStdout();
    try {
      await runAuth(parseArgv(["status", "--json"]), {
        api_url: "http://localhost:8000",
        auth_optional: true,
      });
    } finally {
      captured.restore();
    }
    const parsed = JSON.parse(captured.chunks.join("").trimEnd()) as Record<string, unknown>;
    expect(parsed.status).toBe("success");
    expect(parsed.code).toBe("auth_anonymous");
    expect(parsed.auth_required).toBe(false);
    expect(parsed.authenticated).toBe(false);
    expect(parsed.api_url).toBe("http://localhost:8000");
    expect(process.exitCode).toBe(0);
  });
});
