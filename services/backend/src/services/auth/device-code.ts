/**
 * Device-code grant business logic — the orchestration layer between the
 * RFC 8628 routes (`routes/auth-device.ts`) and the `device_codes` /
 * `mcp_api_tokens` tables.
 *
 * `lp_cli_*` token minting is delegated to the existing
 * `services/cli/tokens.ts#createCliTokenForUser` so the device-code path
 * inherits the same secret-handling, scope, expiry, and quota behavior as
 * the button-mint flow on `/dev`.
 */

import { randomBytes, randomInt } from "node:crypto";

import {
  DEVICE_CODE,
  DEVICE_USER_CODE_ALPHABET,
  type DeviceCodeStatus,
} from "@localpulse/api-contracts";

import { getSettings } from "../../config/env";
import type { PostgresClient } from "../../db/pool";
import {
  approvePendingDeviceCode,
  attachDeviceCodeBoundToken,
  claimApprovedDeviceCode,
  expireDeviceCode,
  findDeviceCodeByDeviceCode,
  findPendingByUserCode,
  insertDeviceCode,
  revertClaimedDeviceCode,
  touchPolledAt,
  type DeviceCodeRow,
} from "../../db/queries/device-codes";
import { createCliTokenForUser, type CreatedCliTokenResponse } from "../cli/tokens";

const DEVICE_CODE_BYTES = 32; // 256 bits, hex-encoded → 64 chars on the wire
const USER_CODE_INSERT_RETRIES = 5;
const PG_UNIQUE_VIOLATION = "23505";

export class DeviceCodeError extends Error {
  readonly status: number;
  readonly code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "DeviceCodeError";
    this.status = status;
    this.code = code;
  }
}

export interface IssuedDeviceCode {
  readonly device_code: string;
  readonly user_code: string;
  readonly expires_in: number;
  readonly interval: number;
}

/**
 * Generate one user_code using crypto.randomInt for unbiased alphabet
 * sampling (rejection-free since the alphabet length is 31 and randomInt's
 * upper bound is exclusive).
 */
function generateUserCode(): string {
  let out = "";
  for (let i = 0; i < DEVICE_CODE.USER_CODE_LENGTH; i += 1) {
    out += DEVICE_USER_CODE_ALPHABET[randomInt(0, DEVICE_USER_CODE_ALPHABET.length)];
  }
  return out;
}

function generateDeviceCode(): string {
  return randomBytes(DEVICE_CODE_BYTES).toString("hex");
}

/**
 * Issue a fresh pending device_code + user_code, retrying on the rare
 * partial-index collision of an in-flight pending user_code.
 */
export async function issueDeviceCode(
  sql: PostgresClient,
  args: { clientUserAgent: string | null },
): Promise<IssuedDeviceCode> {
  const expiresAt = new Date(Date.now() + DEVICE_CODE.EXPIRES_IN_SECONDS * 1000);

  for (let attempt = 0; attempt < USER_CODE_INSERT_RETRIES; attempt += 1) {
    const deviceCode = generateDeviceCode();
    const userCode = generateUserCode();
    try {
      const row = await insertDeviceCode(sql, {
        deviceCode,
        userCode,
        clientUserAgent: args.clientUserAgent,
        expiresAt,
      });
      return {
        device_code: row.device_code,
        user_code: row.user_code,
        expires_in: DEVICE_CODE.EXPIRES_IN_SECONDS,
        interval: DEVICE_CODE.POLL_INTERVAL_SECONDS,
      };
    } catch (err) {
      if (isUniqueViolation(err) && attempt < USER_CODE_INSERT_RETRIES - 1) {
        continue;
      }
      throw err;
    }
  }
  // Unreachable — the loop above either returns or throws.
  throw new DeviceCodeError(
    500,
    "internal_error",
    "Could not insert device-code row after retries (DB unique-violation race or transient write failure). Retry safe in 30s.",
  );
}

function isUniqueViolation(err: unknown): boolean {
  // postgres-js surfaces PG error code as `.code` on the thrown error.
  return (
    typeof err === "object" &&
    err !== null &&
    "code" in err &&
    (err as { code?: string }).code === PG_UNIQUE_VIOLATION
  );
}

export interface ApprovedDeviceCode {
  readonly user_code: string;
  readonly bound_user_id: string;
}

/**
 * Approval click from `/dev` — flip a pending row to approved and bind it
 * to the Hanko-authenticated user. Throws `DeviceCodeError` for the four
 * caller-visible failure modes.
 */
export async function approveDeviceCode(
  sql: PostgresClient,
  args: { userCode: string; userId: string },
): Promise<ApprovedDeviceCode> {
  const existing = await findPendingByUserCode(sql, args.userCode);
  if (!existing) {
    throw new DeviceCodeError(
      404,
      "user_code_not_found",
      "No pending device pairing matches that code (it may have expired or already been approved).",
    );
  }
  if (existing.expires_at.getTime() <= Date.now()) {
    await expireDeviceCode(sql, existing.device_code);
    throw new DeviceCodeError(
      410,
      "expired_token",
      "Device pairing has expired. Re-run `localpulse auth login --device` to start a new pairing.",
    );
  }
  const row = await approvePendingDeviceCode(sql, {
    userCode: args.userCode,
    userId: args.userId,
  });
  if (!row) {
    // The CAS can fail for two distinct reasons now that it also
    // enforces `expires_at > NOW()`: (a) another approval won the race,
    // or (b) the row crossed its TTL between the pre-read and this
    // UPDATE. Re-fetch so the caller sees the real reason.
    const current = await findPendingByUserCode(sql, args.userCode);
    if (!current) {
      // No pending row at this user_code anymore — either consumed/
      // denied by a concurrent actor, or expired and no longer live.
      throw new DeviceCodeError(
        409,
        "already_approved",
        "Device pairing was already approved or is no longer pending.",
      );
    }
    if (current.expires_at.getTime() <= Date.now()) {
      await expireDeviceCode(sql, current.device_code);
      throw new DeviceCodeError(
        410,
        "expired_token",
        "Device pairing has expired. Re-run `localpulse auth login --device` to start a new pairing.",
      );
    }
    // A pending row still exists but CAS failed anyway — treat as
    // already-approved so the operator retries from a fresh pairing.
    throw new DeviceCodeError(
      409,
      "already_approved",
      "Device pairing was already approved.",
    );
  }
  return { user_code: row.user_code, bound_user_id: row.bound_user_id! };
}

export type DeviceTokenPollOutcome =
  | { kind: "pending" }
  | { kind: "slow_down" }
  | { kind: "expired" }
  | { kind: "denied" }
  | { kind: "success"; access_token: string; scope: string };

/**
 * Token-mint dependency injected into `pollDeviceToken`. Production calls
 * `services/cli/tokens.ts#createCliTokenForUser`; tests pass a stub so the
 * device-flow tests don't have to share the global `mock.module` namespace
 * with the CLI-token admin tests (`tokens.test.ts`).
 */
export type CreateCliTokenFn = (
  sql: PostgresClient,
  userId: string,
  args: { name: string },
) => Promise<CreatedCliTokenResponse>;

export interface PollDeviceTokenOptions {
  readonly createCliToken?: CreateCliTokenFn;
}

/**
 * One step of the CLI poll loop. Returns the wire-shaped outcome for the
 * route handler to translate into HTTP status + JSON body. Mints the
 * actual `lp_cli_*` token via `createCliTokenForUser` ON the successful
 * claim — never at approval — so the plaintext is never stored at rest.
 *
 * Race guarantee: the `approved` → `consumed` transition is performed by
 * {@link claimApprovedDeviceCode} BEFORE the network-facing mint call,
 * so two concurrent polls against the same approved row cannot both
 * produce a real `lp_cli_*` token. The losing poll sees `null` back
 * from the CAS and returns `expired`.
 */
export async function pollDeviceToken(
  sql: PostgresClient,
  deviceCode: string,
  options: PollDeviceTokenOptions = {},
): Promise<DeviceTokenPollOutcome> {
  const mintToken = options.createCliToken ?? createCliTokenForUser;
  const row = await findDeviceCodeByDeviceCode(sql, deviceCode);
  if (!row) return { kind: "expired" };

  if (row.status === "denied") return { kind: "denied" };
  if (row.status === "consumed") return { kind: "expired" };
  if (row.status === "expired") return { kind: "expired" };

  // Lazy expiry-on-read for pending/approved rows past their TTL.
  if (row.expires_at.getTime() <= Date.now()) {
    if (row.status === "pending" || row.status === "approved") {
      await expireDeviceCode(sql, row.device_code);
    }
    return { kind: "expired" };
  }

  if (row.status === "pending") {
    if (isPolledTooFast(row.last_polled_at)) {
      return { kind: "slow_down" };
    }
    await touchPolledAt(sql, row.device_code);
    return { kind: "pending" };
  }

  // status === 'approved' — atomically claim the row BEFORE minting so
  // that concurrent polls cannot both produce a token.
  const claimed = await claimApprovedDeviceCode(sql, row.device_code);
  if (!claimed) {
    // Another poll won the CAS race — no token minted here.
    return { kind: "expired" };
  }
  if (!claimed.bound_user_id) {
    // Defensive: an approved row without a bound user is a server bug.
    throw new DeviceCodeError(
      500,
      "internal_error",
      "Internal data inconsistency: device-pairing row was approved without a bound user. Start a new pairing — this row is wedged.",
    );
  }
  const tokenName = deviceTokenName(claimed.client_user_agent);
  let minted: CreatedCliTokenResponse;
  try {
    minted = await mintToken(sql, claimed.bound_user_id, {
      name: tokenName,
    });
  } catch (mintErr) {
    // Compensate: the CAS already flipped the row to `consumed`, but
    // mint failed (CliTokenAdminError from the quota check, transient
    // DB blip, etc.). Revert the claim so the CLI's next poll can
    // retry after the operator resolves the mint failure (e.g. revoke
    // an old token to free a quota slot). Only rows still holding
    // `bound_token_id IS NULL` are eligible — we never undo an
    // already-attached success.
    await revertClaimedDeviceCode(sql, claimed.device_code).catch(() => {
      // Revert failure is non-fatal: the row stays consumed and the
      // original mint error is the one we actually need to surface.
    });
    throw mintErr;
  }
  // Best-effort backfill of the FK link. The token is already minted and
  // active, and the row is already `consumed` — if the follow-up UPDATE
  // fails (transient DB blip), we must NOT turn a successful mint into a
  // 500 for the CLI. The only cost of a missing `bound_token_id` is that
  // the device_code row can't be joined back to `mcp_api_tokens` for
  // audit; the token itself is fully usable and shows up in /dev.
  try {
    await attachDeviceCodeBoundToken(sql, claimed.device_code, minted.token_id);
  } catch {
    // Swallow — the CLI still gets its token below.
  }
  return {
    kind: "success",
    access_token: minted.token,
    // CLI tokens always carry the writeScope — surface the configured value.
    scope: getSettings().cli.writeScope,
  };
}

function isPolledTooFast(lastPolledAt: Date | null): boolean {
  if (!lastPolledAt) return false;
  const elapsedSeconds = (Date.now() - lastPolledAt.getTime()) / 1000;
  return elapsedSeconds < DEVICE_CODE.POLL_INTERVAL_SECONDS;
}

/**
 * Build a human-readable token name from the CLI's User-Agent so the
 * resulting `lp_cli_*` shows up in the /dev token list as e.g.
 * "device:bun-localpulse/0.4.0" instead of an opaque UUID.
 */
function deviceTokenName(userAgent: string | null): string {
  if (!userAgent) return "device:unknown";
  const trimmed = userAgent.trim().slice(0, 100);
  return trimmed ? `device:${trimmed}` : "device:unknown";
}

export type { DeviceCodeRow, DeviceCodeStatus };
