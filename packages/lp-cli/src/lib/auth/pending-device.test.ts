import { afterEach, beforeEach, describe, expect, it } from "bun:test";
import { mkdir, stat, writeFile } from "node:fs/promises";
import { dirname } from "node:path";

import {
  deletePendingDevice,
  getPendingDevicePath,
  loadPendingDevice,
  savePendingDevice,
  type PendingDevice,
} from "./pending-device";
import { captureStderr, setupTempXdgHome, type TempXdgHome } from "../test-fixtures";

const ORIGINAL_ENV = { ...process.env };
let xdg: TempXdgHome;

beforeEach(async () => {
  xdg = await setupTempXdgHome("lp-cli-pending-");
});

afterEach(async () => {
  process.env = { ...ORIGINAL_ENV };
  await xdg.cleanup();
});

const FIXTURE: PendingDevice = {
  device_code: "device-1234567890abcdef1234567890abcdef1234567890abcdef",
  user_code: "ABCD2345",
  verification_uri: "https://localpulse.nl/dev",
  verification_uri_complete: "https://localpulse.nl/dev?user_code=ABCD2345",
  expires_at: "2026-04-20T14:32:11Z",
  interval: 5,
  api_url: "https://localpulse.nl",
};

describe("pending-device", () => {
  it("persists and reloads a pending pairing", async () => {
    await savePendingDevice(FIXTURE);
    expect(await loadPendingDevice()).toEqual(FIXTURE);
  });

  it("writes pending-device with owner-only permissions", async () => {
    await savePendingDevice(FIXTURE);
    const fileStat = await stat(getPendingDevicePath());
    expect(fileStat.mode & 0o777).toBe(0o600);
  });

  it("returns null when the pending file does not exist", async () => {
    expect(await loadPendingDevice()).toBeNull();
  });

  it("deletes the pending file and reports whether it existed", async () => {
    await savePendingDevice(FIXTURE);
    expect(await deletePendingDevice()).toBe(true);
    expect(await loadPendingDevice()).toBeNull();
    expect(await deletePendingDevice()).toBe(false);
  });

  it("warns and returns null for corrupted JSON", async () => {
    const path = getPendingDevicePath();
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, "not-valid-json{{{", "utf8");

    const { chunks, restore } = captureStderr();
    try {
      expect(await loadPendingDevice()).toBeNull();
      expect(chunks.join("")).toContain("corrupted");
    } finally {
      restore();
    }
  });

  it("warns and returns null when required fields are missing", async () => {
    const path = getPendingDevicePath();
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, JSON.stringify({ device_code: "x" }), "utf8");

    const { chunks, restore } = captureStderr();
    try {
      expect(await loadPendingDevice()).toBeNull();
      expect(chunks.join("")).toContain("missing required fields");
    } finally {
      restore();
    }
  });
});
