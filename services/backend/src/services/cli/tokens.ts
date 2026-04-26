/**
 * CLI-token lifecycle service — create / list / revoke.
 *
 * Storage:
 *   - Table `mcp_api_tokens` (same row shape backs both `lp_cli_*` and
 *     `lp_mcp_*` prefixes — `auth/cli-token.ts` verifies them).
 *   - `token_hash` is SHA-256 of the secret half.
 *   - `scopes` is a TEXT[] containing at minimum `settings.cli.writeScope`.
 *
 * Plaintext token layout: `lp_cli_<uuid>_<base64url(32 random bytes)>`.
 */

import { randomUUID, randomBytes } from "node:crypto";

import type { BackendErrorCode } from "@localpulse/api-contracts";

import { getSettings } from "../../config/env";
import { hashTokenSecret } from "../../auth/cli-token";
import {
  countActiveCliTokens,
  insertCliToken,
  listActiveCliTokens,
  resolveUserProfileId,
  revokeCliToken,
  type CliTokenRowRaw,
} from "../../db/queries/cli-tokens";
import type { PostgresClient } from "../../db/pool";

export const CLI_TOKEN_PLAINTEXT_PREFIX = "lp_cli";

export class CliTokenAdminError extends Error {
  readonly status: number;
  readonly errorCode?: BackendErrorCode;
  constructor(
    status: number,
    message: string,
    errorCode?: BackendErrorCode,
  ) {
    super(message);
    this.name = "CliTokenAdminError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export interface SerializedCliToken {
  readonly id: string;
  readonly name: string;
  readonly scopes: string[];
  readonly token_prefix: string;
  readonly expires_at: string | null;
  readonly created_at: string | null;
  readonly last_used_at: string | null;
}

export interface CreatedCliTokenResponse {
  readonly token: string;
  readonly token_id: string;
  readonly name: string;
  readonly scopes: string[];
  readonly token_prefix: string;
  readonly expires_at: string | null;
  readonly created_at: string | null;
}

function isoOrNull(value: Date | null | undefined): string | null {
  if (!value) return null;
  return value.toISOString();
}

function coerceScopes(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.map((s) => String(s));
}

function serializeRow(row: CliTokenRowRaw): SerializedCliToken {
  return {
    id: String(row.id),
    name: row.name,
    scopes: coerceScopes(row.scopes),
    token_prefix: row.token_prefix,
    expires_at: isoOrNull(row.expires_at ?? null),
    created_at: isoOrNull(row.created_at ?? null),
    last_used_at: isoOrNull(row.last_used_at ?? null),
  };
}

/** List all active CLI tokens for the authenticated user. */
export async function listCliTokensForUser(
  sql: PostgresClient,
  userId: string,
): Promise<SerializedCliToken[]> {
  const profileId = await resolveUserProfileId(sql, userId);
  if (!profileId) {
    throw new CliTokenAdminError(
      401,
      "No user account is bound to this request.",
      "account_not_found_for_pairing",
    );
  }
  const rows = await listActiveCliTokens(sql, profileId);
  return rows.map(serializeRow);
}

/**
 * Generate a 32-byte random secret encoded as URL-safe base64.
 */
function generateTokenSecret(): string {
  return randomBytes(32).toString("base64url");
}

export interface CreateCliTokenArgs {
  readonly name: string;
}

/** Create a new CLI token for the authenticated user. */
export async function createCliTokenForUser(
  sql: PostgresClient,
  userId: string,
  args: CreateCliTokenArgs,
): Promise<CreatedCliTokenResponse> {
  const settings = getSettings();
  const profileId = await resolveUserProfileId(sql, userId);
  if (!profileId) {
    throw new CliTokenAdminError(
      401,
      "No user account is bound to this request.",
      "account_not_found_for_pairing",
    );
  }

  const active = await countActiveCliTokens(sql, profileId);
  if (active >= settings.cli.maxActiveTokensPerUser) {
    throw new CliTokenAdminError(
      409,
      `This account already has the maximum number of active CLI tokens (${settings.cli.maxActiveTokensPerUser}).`,
      "cli_token_quota_full",
    );
  }

  const tokenId = randomUUID();
  const secret = generateTokenSecret();
  const tokenHash = hashTokenSecret(secret);
  const tokenPrefix = `${CLI_TOKEN_PLAINTEXT_PREFIX}_${tokenId}`;
  const expiresAt = new Date(
    Date.now() + settings.cli.tokenTtlDays * 24 * 60 * 60 * 1000,
  );

  const row = await insertCliToken(sql, {
    tokenId,
    userId: profileId,
    name: args.name,
    tokenHash,
    tokenPrefix,
    scopes: [settings.cli.writeScope],
    expiresAt,
  });
  if (!row) {
    throw new CliTokenAdminError(
      500,
      "Could not insert CLI token row (DB write failed). Retry safe in 30s; the token was not created.",
    );
  }

  const plaintext = `${tokenPrefix}_${secret}`;
  return {
    token: plaintext,
    token_id: String(row.id),
    name: row.name,
    scopes: coerceScopes(row.scopes),
    token_prefix: row.token_prefix,
    expires_at: isoOrNull(row.expires_at ?? null),
    created_at: isoOrNull(row.created_at ?? null),
  };
}

export interface RevokeCliTokenResult {
  readonly revoked: true;
  readonly token_id: string;
}

/** Revoke one active token owned by `userId`. Throws 404 when not found. */
export async function revokeCliTokenForUser(
  sql: PostgresClient,
  userId: string,
  tokenId: string,
): Promise<RevokeCliTokenResult> {
  // The path param is passed through as-is — invalid UUIDs simply don't
  // match and the caller surfaces a 404.
  const profileId = await resolveUserProfileId(sql, userId);
  if (!profileId) {
    throw new CliTokenAdminError(
      401,
      "No user account is bound to this request.",
      "account_not_found_for_pairing",
    );
  }
  const revokedId = await revokeCliToken(sql, tokenId, profileId);
  if (!revokedId) {
    throw new CliTokenAdminError(404, "CLI token not found.");
  }
  return { revoked: true, token_id: String(revokedId) };
}
