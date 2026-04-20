import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { access } from "node:fs/promises";

import { parseArgv } from "../lib/argv";
import { saveCredentials } from "../lib/credentials";
import {
  getPendingDevicePath,
  loadPendingDevice,
  savePendingDevice,
  type PendingDevice,
} from "../lib/pending-device";
import { setupTempXdgHome, type TempXdgHome } from "../lib/test-fixtures";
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
