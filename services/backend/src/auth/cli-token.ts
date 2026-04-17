/**
 * CLI-token verifier.
 *
 * Port of `shared/cli/tokens.py`. Accepts tokens of the form
 * `lp_cli_<uuid>_<secret>` (also accepts legacy `lp_mcp_` prefix). The
 * trailing segment is SHA-256 hashed and compared in constant time to the
 * stored `token_hash` row in `mcp_api_tokens`. Expires / revocations / scope
 * are enforced.
 */

import { createHash, timingSafeEqual } from "node:crypto";

import type { PostgresClient } from "../db/pool";

export class CliTokenAuthError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "CliTokenAuthError";
  }
}

const CLI_TOKEN_PREFIXES = ["lp_cli", "lp_mcp"] as const;

export interface CliPrincipal {
  readonly tokenId: string;
  readonly userId: string;
  readonly scope: string;
}

export interface CliTokenRecord {
  readonly id: string;
  readonly userId: string;
  readonly tokenHash: string;
  readonly scopes: readonly string[];
  readonly expiresAt: Date | null;
  readonly revokedAt: Date | null;
}

import { UUID_RE } from "../shared/uuid";

export function isCliPlaintextToken(token: string): boolean {
  const trimmed = token.trim();
  return CLI_TOKEN_PREFIXES.some((p) => trimmed.startsWith(`${p}_`));
}

function stripPrefix(token: string): string {
  const trimmed = token.trim();
  for (const prefix of CLI_TOKEN_PREFIXES) {
    const withSep = `${prefix}_`;
    if (trimmed.startsWith(withSep)) {
      return trimmed.slice(withSep.length);
    }
  }
  throw new CliTokenAuthError("Invalid CLI token format");
}

export interface ParsedCliToken {
  readonly tokenId: string;
  readonly secret: string;
}

export function parsePlaintextCliToken(token: string): ParsedCliToken {
  const suffix = stripPrefix(token);
  const underscoreIdx = suffix.indexOf("_");
  if (underscoreIdx <= 0 || underscoreIdx >= suffix.length - 1) {
    throw new CliTokenAuthError("Invalid CLI token format");
  }
  const tokenId = suffix.slice(0, underscoreIdx);
  const secret = suffix.slice(underscoreIdx + 1).trim();
  if (!UUID_RE.test(tokenId)) {
    throw new CliTokenAuthError("Invalid CLI token format");
  }
  if (!secret) {
    throw new CliTokenAuthError("Invalid CLI token format");
  }
  return { tokenId, secret };
}

export function hashTokenSecret(secret: string): string {
  return createHash("sha256").update(secret, "utf8").digest("hex");
}

function equalHashesConstantTime(a: string, b: string): boolean {
  const bufA = Buffer.from(a, "utf8");
  const bufB = Buffer.from(b, "utf8");
  if (bufA.length !== bufB.length) return false;
  return timingSafeEqual(bufA, bufB);
}

async function loadTokenRecord(
  sql: PostgresClient,
  tokenId: string,
): Promise<CliTokenRecord | null> {
  const rows = await sql<
    Array<{
      id: string;
      user_id: string;
      token_hash: string;
      scopes: unknown;
      expires_at: Date | null;
      revoked_at: Date | null;
    }>
  >`
    SELECT id, user_id, token_hash, scopes, expires_at, revoked_at
    FROM mcp_api_tokens
    WHERE id = ${tokenId}
    LIMIT 1
  `;
  const row = rows[0];
  if (!row) return null;
  const rawScopes = row.scopes;
  const scopes = Array.isArray(rawScopes)
    ? rawScopes.map((s) => String(s))
    : [];
  return {
    id: String(row.id),
    userId: String(row.user_id),
    tokenHash: String(row.token_hash ?? ""),
    scopes,
    expiresAt: row.expires_at,
    revokedAt: row.revoked_at,
  };
}

function validateState(record: CliTokenRecord, now: Date): void {
  if (record.revokedAt !== null) {
    throw new CliTokenAuthError("CLI token has been revoked");
  }
  if (record.expiresAt === null || record.expiresAt.getTime() <= now.getTime()) {
    throw new CliTokenAuthError("CLI token has expired");
  }
}

function validateSecret(record: CliTokenRecord, secret: string): void {
  const provided = hashTokenSecret(secret);
  if (!equalHashesConstantTime(record.tokenHash, provided)) {
    throw new CliTokenAuthError("Invalid CLI token");
  }
}

function validateScope(record: CliTokenRecord, scope: string): void {
  if (!record.scopes.includes(scope)) {
    throw new CliTokenAuthError("CLI token missing required scope");
  }
}

export interface AuthenticateCliTokenOptions {
  readonly sql: PostgresClient;
  readonly token: string;
  readonly requiredScope: string;
  readonly now?: Date;
}

/**
 * Authenticate a plaintext CLI token. Returns a CliPrincipal on success.
 * Throws CliTokenAuthError on any validation failure.
 */
export async function authenticateCliToken(
  options: AuthenticateCliTokenOptions,
): Promise<CliPrincipal> {
  const { sql, token, requiredScope } = options;
  const now = options.now ?? new Date();
  const parsed = parsePlaintextCliToken(token);
  const record = await loadTokenRecord(sql, parsed.tokenId);
  if (!record) {
    throw new CliTokenAuthError("Invalid CLI token");
  }
  validateState(record, now);
  validateSecret(record, parsed.secret);
  validateScope(record, requiredScope);
  // Touch last_used_at at most once per minute per token — avoids a write
  // on every authenticated request. Best-effort: never fails auth.
  try {
    await sql`
      UPDATE mcp_api_tokens
      SET last_used_at = NOW()
      WHERE id = ${record.id}
        AND (last_used_at IS NULL OR last_used_at < NOW() - INTERVAL '1 minute')
    `;
  } catch (err) {
    console.warn(
      "[cli-token] failed to touch last_used_at",
      err instanceof Error ? err.message : err,
    );
  }
  return {
    tokenId: record.id,
    userId: record.userId,
    scope: requiredScope,
  };
}
