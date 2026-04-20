/**
 * Raw SQL for the RFC 8628 device-code grant flow.
 *
 * Schema lives at `platform/database/postgres/migrations/20260420120000_add_device_codes.sql`.
 * Lifecycle is one-shot: a row goes pending → approved → consumed (or
 * denied/expired). The unique partial index `idx_device_codes_pending_user_code`
 * guarantees `user_code` lookups are unambiguous within the live window.
 */

import type { PostgresClient } from "../pool";

import type { DeviceCodeStatus } from "@localpulse/api-contracts";

export interface DeviceCodeRow {
  readonly device_code: string;
  readonly user_code: string;
  readonly status: DeviceCodeStatus;
  readonly bound_user_id: string | null;
  readonly bound_token_id: string | null;
  readonly client_user_agent: string | null;
  readonly created_at: Date;
  readonly expires_at: Date;
  readonly approved_at: Date | null;
  readonly consumed_at: Date | null;
  readonly last_polled_at: Date | null;
}

export interface InsertDeviceCodeArgs {
  readonly deviceCode: string;
  readonly userCode: string;
  readonly clientUserAgent: string | null;
  readonly expiresAt: Date;
}

/**
 * INSERT a fresh pending device-code row. Throws on user_code collision
 * against the unique partial index `idx_device_codes_pending_user_code` —
 * the caller retries with a fresh user_code.
 */
export async function insertDeviceCode(
  sql: PostgresClient,
  args: InsertDeviceCodeArgs,
): Promise<DeviceCodeRow> {
  const rows = await sql<DeviceCodeRow[]>`
    INSERT INTO device_codes (
      device_code, user_code, status, client_user_agent, expires_at, created_at
    )
    VALUES (
      ${args.deviceCode},
      ${args.userCode},
      'pending',
      ${args.clientUserAgent},
      ${args.expiresAt},
      NOW()
    )
    RETURNING *
  `;
  return rows[0]!;
}

/** Look up by `device_code` (the opaque value the CLI keeps). */
export async function findDeviceCodeByDeviceCode(
  sql: PostgresClient,
  deviceCode: string,
): Promise<DeviceCodeRow | null> {
  const rows = await sql<DeviceCodeRow[]>`
    SELECT * FROM device_codes WHERE device_code = ${deviceCode} LIMIT 1
  `;
  return rows[0] ?? null;
}

/** Look up the live pending grant by `user_code` (what the operator types). */
export async function findPendingByUserCode(
  sql: PostgresClient,
  userCode: string,
): Promise<DeviceCodeRow | null> {
  const rows = await sql<DeviceCodeRow[]>`
    SELECT * FROM device_codes
    WHERE user_code = ${userCode}
      AND status = 'pending'
    LIMIT 1
  `;
  return rows[0] ?? null;
}

/**
 * Mark a non-terminal row (pending or approved) as expired in a single
 * statement. The caller is responsible for only invoking this past TTL.
 */
export async function expireDeviceCode(
  sql: PostgresClient,
  deviceCode: string,
): Promise<void> {
  await sql`
    UPDATE device_codes
    SET status = 'expired'
    WHERE device_code = ${deviceCode}
      AND status IN ('pending', 'approved')
  `;
}

/**
 * Bump `last_polled_at` to NOW() on a pending row. The slow_down check
 * is performed by the caller against the row read just before this
 * UPDATE, so no return value is needed.
 */
export async function touchPolledAt(
  sql: PostgresClient,
  deviceCode: string,
): Promise<void> {
  await sql`
    UPDATE device_codes
    SET last_polled_at = NOW()
    WHERE device_code = ${deviceCode}
      AND status = 'pending'
  `;
}

export interface ApproveDeviceCodeArgs {
  readonly userCode: string;
  readonly userId: string;
}

/**
 * Bind a pending grant to a user and flip status to `approved`. Returns
 * the updated row, or `null` if no pending grant matched — either the
 * user_code was unknown, already approved, or the TTL elapsed between
 * the pre-read in {@link approveDeviceCode} and this UPDATE. The
 * `expires_at > NOW()` predicate keeps the freshness check atomic with
 * the CAS so an approval can't slip past the 10-minute window.
 */
export async function approvePendingDeviceCode(
  sql: PostgresClient,
  args: ApproveDeviceCodeArgs,
): Promise<DeviceCodeRow | null> {
  const rows = await sql<DeviceCodeRow[]>`
    UPDATE device_codes
    SET status = 'approved',
        bound_user_id = ${args.userId},
        approved_at = NOW()
    WHERE user_code = ${args.userCode}
      AND status = 'pending'
      AND expires_at > NOW()
    RETURNING *
  `;
  return rows[0] ?? null;
}

/**
 * Atomic compare-and-swap that transitions `approved` → `consumed` in a
 * single statement. Returns the claimed row, or `null` when the status
 * was no longer `approved` (another poll already won the race, the row
 * was denied, etc.) or when the row crossed its TTL between the caller's
 * pre-read and this UPDATE. Run this **before** minting the CLI token
 * so that two concurrent polls cannot both produce a real `lp_cli_*`
 * token from the same grant, and so an expired grant cannot slip past
 * the 10-minute window. `bound_token_id` is attached separately via
 * {@link attachDeviceCodeBoundToken} once minting succeeds.
 */
export async function claimApprovedDeviceCode(
  sql: PostgresClient,
  deviceCode: string,
): Promise<DeviceCodeRow | null> {
  const rows = await sql<DeviceCodeRow[]>`
    UPDATE device_codes
    SET status = 'consumed',
        consumed_at = NOW()
    WHERE device_code = ${deviceCode}
      AND status = 'approved'
      AND expires_at > NOW()
    RETURNING *
  `;
  return rows[0] ?? null;
}

/**
 * Record the freshly-minted `lp_cli_*` token id on a row that was just
 * claimed by {@link claimApprovedDeviceCode}. Kept as a separate step so
 * the atomic claim above can run before the network-facing mint call.
 */
export async function attachDeviceCodeBoundToken(
  sql: PostgresClient,
  deviceCode: string,
  boundTokenId: string,
): Promise<void> {
  await sql`
    UPDATE device_codes
    SET bound_token_id = ${boundTokenId}
    WHERE device_code = ${deviceCode}
  `;
}

/**
 * Compensate a failed mint after {@link claimApprovedDeviceCode} has
 * already flipped the row to `consumed`. Only reverts rows that were
 * claimed but not yet attached to a token (`bound_token_id IS NULL`),
 * so a concurrent successful claim can't be undone by a late retry.
 * Returns `true` if the revert actually hit a row.
 */
export async function revertClaimedDeviceCode(
  sql: PostgresClient,
  deviceCode: string,
): Promise<boolean> {
  const rows = await sql<{ device_code: string }[]>`
    UPDATE device_codes
    SET status = 'approved',
        consumed_at = NULL
    WHERE device_code = ${deviceCode}
      AND status = 'consumed'
      AND bound_token_id IS NULL
    RETURNING device_code
  `;
  return rows.length > 0;
}
