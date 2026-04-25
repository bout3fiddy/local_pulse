/**
 * Pending RFC 8628 device-code pairing state persisted between CLI
 * invocations. Non-TTY callers (agents, pipes, CI) can't hold a blocking
 * poll across turns — they issue a code, exit with a pairing-required
 * signal, and rely on this file to pick up the same `device_code` on the
 * next invocation.
 *
 * Mirrors `credentials.ts`: XDG_CONFIG_HOME-aware path, mode 0600, ENOENT
 * returns null, corrupt JSON warns to stderr and returns null.
 *
 * The `device_code` here is a bearer credential until the user approves
 * in a browser — treat it like a token (0600, don't log the raw value).
 */

import { chmod, mkdir, readFile, unlink, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

import { isMissingFileError } from "./credentials";
import { emitWarning } from "../emit";

export type PendingDevice = {
  device_code: string;
  user_code: string;
  verification_uri: string;
  verification_uri_complete: string;
  /** ISO 8601 — CLI wall-clock at issue time + `expires_in` seconds. UX
   * hint only; the server's `expired_token` response is authoritative. */
  expires_at: string;
  interval: number;
  /** The API base URL the pairing was issued against. If the operator
   * runs `localpulse config set api-url ...` between issue and rerun,
   * the stored `device_code` is invalid for the new target — callers
   * treat a mismatch as stale. */
  api_url: string;
};

export function getPendingDevicePath(): string {
  return join(
    process.env.XDG_CONFIG_HOME?.trim() || join(homedir(), ".config"),
    "localpulse",
    "pending-device.json",
  );
}

export async function savePendingDevice(pending: PendingDevice): Promise<void> {
  const path = getPendingDevicePath();
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, JSON.stringify(pending, null, 2) + "\n", {
    encoding: "utf8",
    mode: 0o600,
  });
  await chmod(path, 0o600);
}

export async function loadPendingDevice(): Promise<PendingDevice | null> {
  const path = getPendingDevicePath();
  let raw: string;
  try {
    raw = await readFile(path, "utf8");
  } catch (error) {
    if (isMissingFileError(error)) return null;
    throw error;
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    emitWarning(
      "pending_device_corrupted",
      { path },
      {
        humanText: `Warning: pending-device file is corrupted (${path}). Discarding.\n`,
      },
    );
    return null;
  }

  if (!isPendingDevice(parsed)) {
    emitWarning(
      "pending_device_invalid_shape",
      { path },
      {
        humanText: `Warning: pending-device file is missing required fields (${path}). Discarding.\n`,
      },
    );
    return null;
  }
  return parsed;
}

export async function deletePendingDevice(): Promise<boolean> {
  const path = getPendingDevicePath();
  try {
    await unlink(path);
    return true;
  } catch (error) {
    if (isMissingFileError(error)) return false;
    throw error;
  }
}

function isPendingDevice(value: unknown): value is PendingDevice {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.device_code === "string" &&
    typeof v.user_code === "string" &&
    typeof v.verification_uri === "string" &&
    typeof v.verification_uri_complete === "string" &&
    typeof v.expires_at === "string" &&
    typeof v.interval === "number" &&
    typeof v.api_url === "string"
  );
}
