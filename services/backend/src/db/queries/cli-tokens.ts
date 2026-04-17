/**
 * Raw SQL for the CLI-token admin surface.
 *
 * Port of the queries hard-coded inside
 * `src/local_pulse/public_runtime/api/cli_token_routes.py`. They operate on
 * the `mcp_api_tokens` table (the same storage backing
 * `auth/cli-token.ts` verification).
 */

import type { PostgresClient } from "../pool";

export interface CliTokenRowRaw {
  readonly id: string;
  readonly name: string;
  readonly scopes: unknown;
  readonly token_prefix: string;
  readonly expires_at: Date | null;
  readonly created_at: Date | null;
  readonly last_used_at: Date | null;
}

export interface CreatedCliTokenRowRaw {
  readonly id: string;
  readonly name: string;
  readonly scopes: unknown;
  readonly token_prefix: string;
  readonly expires_at: Date | null;
  readonly created_at: Date | null;
}

/**
 * List active CLI tokens owned by the given user, mirroring the Python
 * `/api/cli/tokens` GET handler (`revoked_at IS NULL` + `expires_at > NOW()`,
 * ordered by `created_at DESC`, capped at 10 rows).
 */
export async function listActiveCliTokens(
  sql: PostgresClient,
  userId: string,
): Promise<CliTokenRowRaw[]> {
  const rows = await sql<CliTokenRowRaw[]>`
    SELECT id, name, scopes, token_prefix, expires_at, created_at, last_used_at
    FROM mcp_api_tokens
    WHERE user_id = ${userId}
      AND revoked_at IS NULL
      AND expires_at > NOW()
    ORDER BY created_at DESC
    LIMIT 10
  `;
  return rows;
}

/** Count active tokens for quota enforcement in the POST handler. */
export async function countActiveCliTokens(
  sql: PostgresClient,
  userId: string,
): Promise<number> {
  const rows = await sql<{ count: string | number }[]>`
    SELECT COUNT(*)::int AS count
    FROM mcp_api_tokens
    WHERE user_id = ${userId}
      AND revoked_at IS NULL
      AND expires_at > NOW()
  `;
  const raw = rows[0]?.count;
  if (typeof raw === "number") return raw;
  if (typeof raw === "string") {
    const parsed = Number.parseInt(raw, 10);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  return 0;
}

export interface InsertCliTokenArgs {
  readonly tokenId: string;
  readonly userId: string;
  readonly name: string;
  readonly tokenHash: string;
  readonly tokenPrefix: string;
  readonly scopes: readonly string[];
  readonly expiresAt: Date;
}

/** INSERT a new CLI token row and return the columns the API serializes. */
export async function insertCliToken(
  sql: PostgresClient,
  args: InsertCliTokenArgs,
): Promise<CreatedCliTokenRowRaw | null> {
  const rows = await sql<CreatedCliTokenRowRaw[]>`
    INSERT INTO mcp_api_tokens (
      id, user_id, name, token_hash, token_prefix, scopes, expires_at, created_at
    )
    VALUES (
      ${args.tokenId},
      ${args.userId},
      ${args.name},
      ${args.tokenHash},
      ${args.tokenPrefix},
      ${args.scopes as unknown as string[]},
      ${args.expiresAt},
      NOW()
    )
    RETURNING id, name, scopes, token_prefix, expires_at, created_at
  `;
  return rows[0] ?? null;
}

/**
 * Revoke an active CLI token owned by `userId`. Returns the token_id when
 * a row was actually updated, or null when nothing matched (404 caller side).
 */
export async function revokeCliToken(
  sql: PostgresClient,
  tokenId: string,
  userId: string,
): Promise<string | null> {
  const rows = await sql<{ id: string }[]>`
    UPDATE mcp_api_tokens
    SET revoked_at = NOW()
    WHERE id = ${tokenId}
      AND user_id = ${userId}
      AND revoked_at IS NULL
    RETURNING id
  `;
  return rows[0]?.id ?? null;
}

/**
 * Resolve the authenticated user's internal UUID from `user_profiles`.
 * Mirrors the Python helper `_resolve_auth_user_id_for_cli` — if the row
 * is missing we surface a 401 upstream (the caller should re-sign-in).
 */
export async function resolveUserProfileId(
  sql: PostgresClient,
  userId: string,
): Promise<string | null> {
  const rows = await sql<{ id: string }[]>`
    SELECT id
    FROM user_profiles
    WHERE id = ${userId}
    LIMIT 1
  `;
  return rows[0]?.id ?? null;
}
