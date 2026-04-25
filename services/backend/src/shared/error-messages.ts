/**
 * Shared authentication / state error messages. Route handlers should
 * import these instead of hard-coding strings to keep error bodies
 * consistent across domains.
 *
 * Discipline: messages name WHAT failed and the resource state. They
 * are CONSUMER-AGNOSTIC — no `localpulse <cmd>` / `LP_TOKEN` references.
 * Recovery prose lives on the consumer side: the CLI maps backend
 * `code` values to remedies in `packages/lp-cli/src/lib/emit/remedies.ts`;
 * the SPA / MCP do their own equivalent. See `services/backend/AGENTS.md`
 * § Error message discipline.
 */

export const AuthErrorMessages = {
  MISSING_AUTH_HEADER:
    "No Authorization header on the request.",
  INVALID_AUTH_FORMAT:
    "Authorization header is malformed (expected `Bearer <token>`).",
  INVALID_OR_EXPIRED_TOKEN:
    "Token rejected by the auth verifier (expired, revoked, or signed by a different issuer).",
  TOKEN_MISSING_EMAIL:
    "Token has no email claim — minted before the email-required policy.",
  TOKEN_EXPIRED_SIGN_IN:
    "Token expired or revoked.",
  UPLOAD_NOT_CONFIGURED:
    "Upload feature is not configured on this deployment (storage credentials missing).",
  AUTHENTICATION_UNAVAILABLE:
    "Auth verifier upstream error (JWKS fetch failed or CLI-token store unreachable).",
  JWT_AUTH_REQUIRED:
    "This endpoint requires a Hanko JWT (web sign-in); CLI tokens cannot self-rotate.",
  CLI_TOKEN_USER_GONE:
    "CLI token references a user account that no longer exists.",
  // Defense-in-depth: emitted when a route's `if (!user)` fires after
  // authRequired() should have populated `user`. Same wire shape as a
  // true 401 from the middleware path.
  NOT_AUTHENTICATED:
    "No authenticated user on the request.",
} as const;

export const StateErrorMessages = {
  DB_NOT_CONNECTED:
    "Database connection pool not initialized (server starting or shutting down). Retry safe in 30s.",
  COMBINED_PROCESSOR_NOT_INITIALIZED:
    "Combined processor not initialized — server has not finished startup. Retry safe in 30s.",
} as const;

export type AuthErrorMessage =
  (typeof AuthErrorMessages)[keyof typeof AuthErrorMessages];
