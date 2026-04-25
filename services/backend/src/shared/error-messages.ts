/**
 * Shared authentication / state error messages. Route handlers should import
 * these instead of hard-coding strings to keep error bodies consistent across
 * domains.
 *
 * Discipline: every message names the specific failure AND the recovery the
 * caller can take. CLI agents read these verbatim as the `message` field of
 * the failure envelope and dispatch on the recovery prose. See
 * `services/backend/AGENTS.md` § Error message discipline.
 */

export const AuthErrorMessages = {
  MISSING_AUTH_HEADER:
    "No Authorization header. Run `localpulse auth login --device` to pair a CLI token, or set LP_TOKEN=lp_cli_...",
  INVALID_AUTH_FORMAT:
    "Authorization header is malformed (expected `Bearer <token>`). Reissue a token via `localpulse auth login --device` and retry.",
  INVALID_OR_EXPIRED_TOKEN:
    "Token rejected by the auth verifier (expired, revoked, or signed by a different issuer). Run `localpulse auth login --device` to pair a fresh token.",
  TOKEN_MISSING_EMAIL:
    "Token has no email claim — this token was minted before the email-required policy. Reissue via `localpulse auth login --device`.",
  TOKEN_EXPIRED_SIGN_IN:
    "Token expired or revoked. Sign in again to continue.",
  UPLOAD_NOT_CONFIGURED:
    "Upload feature is not configured on this deployment (storage credentials missing). Contact the administrator — this is an ops issue, not a CLI bug.",
  AUTHENTICATION_UNAVAILABLE:
    "Auth verifier upstream error (JWKS fetch failed or CLI-token store unreachable). Retry safe in 30s; if persistent, this is an ops incident — check `/health`.",
  JWT_AUTH_REQUIRED:
    "This endpoint mints or rotates CLI tokens and requires a Hanko JWT (web sign-in). CLI tokens cannot self-rotate — sign in via the web app and retry.",
  CLI_TOKEN_USER_GONE:
    "CLI token references a user account that no longer exists. Reissue via `localpulse auth login --device`.",
  // Defense-in-depth: emitted when a route's `if (!user)` fires after
  // authRequired() should have populated `user`. Wire-consistent with
  // MISSING_AUTH_HEADER so CLI agents see the same recovery prose
  // regardless of which middleware layer rejected.
  NOT_AUTHENTICATED:
    "No authenticated user on the request. Run `localpulse auth login --device` to pair a CLI token, or set LP_TOKEN=lp_cli_...",
} as const;

export const StateErrorMessages = {
  DB_NOT_CONNECTED:
    "Database connection pool not initialized (server starting or shutting down). Retry safe in 30s.",
  COMBINED_PROCESSOR_NOT_INITIALIZED:
    "Combined processor not initialized — server has not finished startup. Retry safe in 30s.",
} as const;

export type AuthErrorMessage =
  (typeof AuthErrorMessages)[keyof typeof AuthErrorMessages];
