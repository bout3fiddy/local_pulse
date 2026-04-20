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

/** Mark a pending row as expired in a single statement. */
export async function expireDeviceCode(
  sql: PostgresClient,
  deviceCode: string,
): Promise<void> {
  await sql`
    UPDATE device_codes
    SET status = 'expired'
    WHERE device_code = ${deviceCode}
      AND status = 'pending'
  `;
}

/**
 * Bump `last_polled_at` to NOW() on a pending row. Returns the previous
 * value so the route can enforce RFC 8628 § 3.5 `slow_down`.
 */
export async function touchPolledAt(
  sql: PostgresClient,
  deviceCode: string,
): Promise<Date | null> {
  const rows = await sql<{ last_polled_at: Date | null }[]>`
    UPDATE device_codes
    SET last_polled_at = NOW()
    WHERE device_code = ${deviceCode}
      AND status = 'pending'
    RETURNING (
      SELECT last_polled_at
      FROM device_codes
      WHERE device_code = ${deviceCode}
    ) AS last_polled_at
  `;
  return rows[0]?.last_polled_at ?? null;
}

export interface ApproveDeviceCodeArgs {
  readonly userCode: string;
  readonly userId: string;
}

/**
 * Bind a pending grant to a user and flip status to `approved`. Returns
 * the updated row, or `null` if no pending grant matched.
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
    RETURNING *
  `;
  return rows[0] ?? null;
}

/**
 * Mark an approved row as consumed and record the minted token_id.
 * Returns the consumed row, or `null` if status was no longer `approved`
 * (e.g. another poll already won the race).
 */
export async function consumeApprovedDeviceCode(
  sql: PostgresClient,
  deviceCode: string,
  boundTokenId: string,
): Promise<DeviceCodeRow | null> {
  const rows = await sql<DeviceCodeRow[]>`
    UPDATE device_codes
    SET status = 'consumed',
        bound_token_id = ${boundTokenId},
        consumed_at = NOW()
    WHERE device_code = ${deviceCode}
      AND status = 'approved'
    RETURNING *
  `;
  return rows[0] ?? null;
}
