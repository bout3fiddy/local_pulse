/**
 * Auth middleware.
 *
 * - Parses `Authorization: Bearer <token>`.
 * - Dispatches on prefix: `lp_cli_*` / `lp_mcp_*` → CLI-token verifier;
 *   otherwise → Hanko JWT verifier.
 * - Attaches `c.set('user', { email, internalUserId, source })` on success.
 * - Honors LOCAL_MODE auth bypass (see `auth/bypass.ts`).
 *
 * `authRequired` short-circuits with 401 on failure; `authOptional`
 * proceeds with `user = null`.
 */

import type { Context, MiddlewareHandler } from "hono";

import {
  authenticateCliToken,
  isCliPlaintextToken,
  CliTokenAuthError,
} from "../auth/cli-token";
import { getAuthBypassUser } from "../auth/bypass";
import {
  AuthInfrastructureError,
  TokenValidationError,
  verifyHankoJwt,
} from "../auth/token";
import { resolveInternalUserId } from "../auth/user-identity";
import { getSettings } from "../config/env";
import { getPool } from "../db/pool";
import { AuthErrorMessages } from "../shared/error-messages";
import { simpleError } from "../shared/error-responses";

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

function extractBearer(
  c: Context,
): { ok: true; token: string } | { ok: false; response: Response } {
  const header = c.req.header("authorization") ?? c.req.header("Authorization");
  if (!header) {
    return {
      ok: false,
      response: c.json(simpleError(AuthErrorMessages.MISSING_AUTH_HEADER), 401),
    };
  }
  const parts = header.split(" ");
  if (parts.length !== 2 || parts[0].toLowerCase() !== "bearer" || !parts[1]) {
    return {
      ok: false,
      response: c.json(simpleError(AuthErrorMessages.INVALID_AUTH_FORMAT), 401),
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
  const internalUserId = await resolveInternalUserId(
    sql,
    claims.userId,
    claims.email,
  );
  return {
    email: claims.email,
    internalUserId,
    source: "jwt",
  };
}

async function authenticateCli(token: string): Promise<AuthenticatedUser> {
  const sql = getPool();
  const settings = getSettings();
  const principal = await authenticateCliToken({
    sql,
    token,
    requiredScope: settings.cli.writeScope,
  });
  // The CLI-token record stores `user_id` — callers typically need the
  // normalized email too. Look it up from user_profiles.
  const rows = await sql<{ email: string | null }[]>`
    SELECT lower(trim(email)) AS email
    FROM user_profiles
    WHERE id = ${principal.userId}
      AND email IS NOT NULL
      AND btrim(email) <> ''
    LIMIT 1
  `;
  const email = rows[0]?.email;
  if (!email) {
    throw new CliTokenAuthError("Token user account no longer exists");
  }
  return {
    email,
    internalUserId: principal.userId,
    source: "cli-token",
    tokenId: principal.tokenId,
  };
}

async function resolveUser(token: string): Promise<AuthenticatedUser> {
  if (isCliPlaintextToken(token)) {
    return authenticateCli(token);
  }
  return authenticateJwt(token);
}

function handleAuthError(c: Context, err: unknown): Response {
  if (err instanceof TokenValidationError || err instanceof CliTokenAuthError) {
    return c.json(simpleError(AuthErrorMessages.INVALID_OR_EXPIRED_TOKEN), 401);
  }
  if (err instanceof AuthInfrastructureError) {
    return c.json(simpleError("Authentication unavailable"), 500);
  }
  // Unexpected exceptions (DB driver errors, JWKS fetch failures that escape
  // AuthInfrastructureError, etc.) indicate a backend problem — not a bad
  // credential — so surface a 500 rather than masking the incident as 401.
  console.error("Unexpected authentication error", err);
  return c.json(simpleError("Authentication unavailable"), 500);
}

function attachBypassIfActive(c: Context): boolean {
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
 * Routes that mint or modify CLI tokens (POST /api/cli/tokens, the device-code
 * approval endpoint) require Hanko JWT auth — never CLI-token auth — so the
 * surface that rotates credentials always survives the credential being
 * revoked. Returns the JSON 401 response when the caller used a CLI token,
 * otherwise the authenticated user.
 */
export function requireJwtUser(c: {
  get: (key: "user") => AuthenticatedUser | null;
  json: (body: unknown, status: 401) => Response;
}): AuthenticatedUser | Response {
  const user = c.get("user");
  if (!user || user.source === "cli-token") {
    return c.json(simpleError("JWT authentication required"), 401);
  }
  return user;
}

/** Middleware that requires a valid bearer token. */
export function authRequired(): MiddlewareHandler {
  return async (c, next) => {
    if (attachBypassIfActive(c)) {
      await next();
      return;
    }
    const parsed = extractBearer(c);
    if (!parsed.ok) return parsed.response;
    try {
      const user = await resolveUser(parsed.token);
      c.set("user", user);
    } catch (err) {
      return handleAuthError(c, err);
    }
    await next();
  };
}

/** Middleware that attaches user when the token is valid; proceeds otherwise. */
export function authOptional(): MiddlewareHandler {
  return async (c, next) => {
    if (attachBypassIfActive(c)) {
      await next();
      return;
    }
    const header = c.req.header("authorization") ?? c.req.header("Authorization");
    if (!header) {
      c.set("user", null);
      await next();
      return;
    }
    const parsed = extractBearer(c);
    if (!parsed.ok) {
      c.set("user", null);
      await next();
      return;
    }
    try {
      const user = await resolveUser(parsed.token);
      c.set("user", user);
    } catch {
      c.set("user", null);
    }
    await next();
  };
}
