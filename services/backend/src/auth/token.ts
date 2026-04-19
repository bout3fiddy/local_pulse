/**
 * Hanko JWT verifier.
 *
 * Wraps `jose.createRemoteJWKSet` (which caches JWKS internally) and validates
 * RS256-signed tokens against Hanko's issuer / JWKS. Extracts Hanko-specific
 * nested email claim (only returns when `is_verified: true`).
 */

import { createRemoteJWKSet, jwtVerify, errors as joseErrors } from "jose";

import { getSettings } from "../config/env";
import { normalizeEmail } from "../shared/text-utils";

export interface VerifiedTokenClaims {
  readonly userId: string;
  readonly email: string | null;
  readonly sessionId: string | null;
}

export class TokenValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "TokenValidationError";
  }
}

export class AuthInfrastructureError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "AuthInfrastructureError";
  }
}

interface HankoProviderConfig {
  readonly apiUrl: string;
  readonly jwksUrl: string;
  readonly acceptedIssuers: readonly string[];
}

function normalizeIssuer(value: string): string {
  const trimmed = value.trim();
  return trimmed.endsWith("/") ? trimmed : `${trimmed}/`;
}

let cached: {
  provider: HankoProviderConfig;
  acceptedIssuers: ReadonlySet<string>;
  remote: ReturnType<typeof createRemoteJWKSet>;
} | null = null;

function getHankoProvider(): HankoProviderConfig {
  const settings = getSettings();
  if (settings.hanko.provider !== "hanko") {
    throw new AuthInfrastructureError(
      `Unsupported auth provider: ${settings.hanko.provider}`,
    );
  }
  const apiUrl = settings.hanko.apiUrl;
  if (!apiUrl) {
    throw new AuthInfrastructureError(
      "HANKO_API_URL is required when AUTH_PROVIDER=hanko",
    );
  }
  const base = apiUrl.replace(/\/+$/, "");
  return {
    apiUrl: base,
    jwksUrl: `${base}/.well-known/jwks.json`,
    acceptedIssuers: [base],
  };
}

function getRemoteJwks(): {
  provider: HankoProviderConfig;
  acceptedIssuers: ReadonlySet<string>;
  remote: ReturnType<typeof createRemoteJWKSet>;
} {
  const provider = getHankoProvider();
  if (cached && cached.provider.apiUrl === provider.apiUrl) {
    return cached;
  }
  const remote = createRemoteJWKSet(new URL(provider.jwksUrl), {
    cacheMaxAge: 3_600_000,
    cooldownDuration: 30_000,
  });
  const acceptedIssuers = new Set(
    provider.acceptedIssuers.map(normalizeIssuer),
  );
  cached = { provider, acceptedIssuers, remote };
  return cached;
}

function extractEmail(raw: unknown): string | null {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === "object" && !Array.isArray(raw)) {
    const obj = raw as { is_verified?: unknown; address?: unknown };
    if (obj.is_verified !== true) return null;
    if (typeof obj.address !== "string") return null;
    return normalizeEmail(obj.address);
  }
  if (typeof raw === "string") {
    return normalizeEmail(raw);
  }
  return null;
}

/**
 * Verify a Hanko-issued JWT. Returns normalized claims on success. Throws
 * TokenValidationError on bad signature / claims, AuthInfrastructureError on
 * JWKS fetch failures.
 */
export async function verifyHankoJwt(token: string): Promise<VerifiedTokenClaims> {
  const { acceptedIssuers, remote } = getRemoteJwks();
  try {
    const { payload } = await jwtVerify(token, remote, { clockTolerance: 30 });
    const issuer = typeof payload.iss === "string" ? payload.iss : null;
    if (!issuer) {
      throw new TokenValidationError("Token missing iss claim");
    }
    if (!acceptedIssuers.has(normalizeIssuer(issuer))) {
      throw new TokenValidationError(`Invalid iss claim: ${issuer}`);
    }
    const userId =
      typeof payload.sub === "string" ? payload.sub.trim() : "";
    if (!userId) {
      throw new TokenValidationError("Token missing sub claim");
    }
    const email = extractEmail(payload.email);
    const sessionId =
      typeof payload.session_id === "string" ? payload.session_id : null;
    return { userId, email, sessionId };
  } catch (err) {
    if (err instanceof TokenValidationError) throw err;
    if (
      err instanceof joseErrors.JOSEError &&
      (err.code === "ERR_JWT_EXPIRED" ||
        err.code === "ERR_JWS_SIGNATURE_VERIFICATION_FAILED" ||
        err.code === "ERR_JWT_CLAIM_VALIDATION_FAILED" ||
        err.code === "ERR_JWKS_NO_MATCHING_KEY")
    ) {
      throw new TokenValidationError(err.message);
    }
    if (err instanceof joseErrors.JOSEError) {
      throw new AuthInfrastructureError(err.message);
    }
    throw new AuthInfrastructureError((err as Error).message);
  }
}

/** Clear the cached JWKS remote (tests only). */
export function resetJwksCacheForTesting(): void {
  cached = null;
}
