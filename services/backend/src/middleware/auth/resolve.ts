import type { Context } from "hono";

import {
  authenticateCliToken,
  isCliPlaintextToken,
  CliTokenAuthError,
} from "../../auth/cli-token";
import { getAuthBypassUser } from "../../auth/bypass";
import {
  AuthInfrastructureError,
  TokenValidationError,
  verifyHankoJwt,
} from "../../auth/token";
import { resolveInternalUserId } from "../../auth/user-identity";
import { getSettings } from "../../config/env";
import { getPool } from "../../db/pool";
import { AuthErrorMessages } from "../../shared/error-messages";
import { codedError } from "../../shared/error-responses";

export type AuthSource = "jwt" | "cli-token" | "bypass";

export interface AuthenticatedUser {
  readonly email: string;
  readonly internalUserId: string;
  readonly source: AuthSource;
  readonly tokenId?: string;
}

export type AuthContextVars = {
  user: AuthenticatedUser | null;
};

export function extractBearer(
  c: Context,
): { ok: true; token: string } | { ok: false; response: Response } {
  const header = c.req.header("authorization") ?? c.req.header("Authorization");
  if (!header) {
    return {
      ok: false,
      response: c.json(
        codedError(AuthErrorMessages.MISSING_AUTH_HEADER, "auth_header_missing"),
        401,
      ),
    };
  }
  const parts = header.split(" ");
  if (parts.length !== 2 || parts[0].toLowerCase() !== "bearer" || !parts[1]) {
    return {
      ok: false,
      response: c.json(
        codedError(AuthErrorMessages.INVALID_AUTH_FORMAT, "auth_header_malformed"),
        401,
      ),
    };
  }
  return { ok: true, token: parts[1] };
}

async function authenticateJwt(token: string): Promise<AuthenticatedUser> {
  const claims = await verifyHankoJwt(token);
  if (!claims.email) {
    throw new TokenValidationError(AuthErrorMessages.TOKEN_MISSING_EMAIL);
  }
  const sql = getPool();
  const internalUserId = await resolveInternalUserId(sql, claims.userId, claims.email);
  return { email: claims.email, internalUserId, source: "jwt" };
}

async function authenticateCli(token: string): Promise<AuthenticatedUser> {
  const sql = getPool();
  const settings = getSettings();
  const principal = await authenticateCliToken({
    sql,
    token,
    requiredScope: settings.cli.writeScope,
  });
  // The CLI-token record stores `user_id`; callers typically need the
  // normalized email too, so look it up from user_profiles here.
  const rows = await sql<{ email: string | null }[]>`
    SELECT lower(trim(email)) AS email
    FROM user_profiles
    WHERE id = ${principal.userId}
      AND email IS NOT NULL
      AND btrim(email) <> ''
    LIMIT 1
  `;
  const email = rows[0]?.email;
  if (!email) throw new CliTokenAuthError(AuthErrorMessages.CLI_TOKEN_USER_GONE);
  return {
    email,
    internalUserId: principal.userId,
    source: "cli-token",
    tokenId: principal.tokenId,
  };
}

export async function resolveUser(token: string): Promise<AuthenticatedUser> {
  if (isCliPlaintextToken(token)) return authenticateCli(token);
  return authenticateJwt(token);
}

export function handleAuthError(c: Context, err: unknown): Response {
  if (err instanceof TokenValidationError || err instanceof CliTokenAuthError) {
    return c.json(
      codedError(AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN, "auth_token_invalid"),
      401,
    );
  }
  if (err instanceof AuthInfrastructureError) {
    return c.json(
      codedError(
        AuthErrorMessages.AUTHENTICATION_UNAVAILABLE,
        "auth_infrastructure_failed",
      ),
      500,
    );
  }
  // Unexpected exceptions (DB driver errors, JWKS fetch failures that escape
  // AuthInfrastructureError, etc.) indicate a backend problem — not a bad
  // credential — so surface a 500 rather than masking the incident as 401.
  console.error("Unexpected authentication error", err);
  return c.json(
    codedError(
      AuthErrorMessages.AUTHENTICATION_UNAVAILABLE,
      "auth_infrastructure_failed",
    ),
    500,
  );
}

export function attachBypassIfActive(c: Context): boolean {
  const bypassUser = getAuthBypassUser();
  if (!bypassUser) return false;
  c.set("user", {
    email: bypassUser.email,
    internalUserId: bypassUser.id,
    source: "bypass",
  } satisfies AuthenticatedUser);
  return true;
}

/**
 * Routes that mint or modify CLI tokens (POST /api/cli/tokens, the
 * device-code approval endpoint) require Hanko JWT auth — never CLI-
 * token auth — so the surface that rotates credentials always survives
 * the credential being revoked. Returns a JSON 401 response when the
 * caller used a CLI token, otherwise the authenticated user.
 */
export function requireJwtUser(c: {
  get: (key: "user") => AuthenticatedUser | null;
  json: (body: unknown, status: 401) => Response;
}): AuthenticatedUser | Response {
  const user = c.get("user");
  if (!user || user.source === "cli-token") {
    return c.json(
      codedError(AuthErrorMessages.JWT_AUTH_REQUIRED, "auth_jwt_required"),
      401,
    );
  }
  return user;
}
