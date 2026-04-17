/**
 * Shared authentication / state error messages. Port of
 * `shared/error_messages.py`. Route handlers should import these instead of
 * hard-coding strings to keep error bodies consistent across domains.
 */

export const AuthErrorMessages = {
  MISSING_AUTH_HEADER: "Missing Authorization header",
  INVALID_AUTH_FORMAT:
    "Invalid Authorization header format. Expected: Bearer <token>",
  INVALID_OR_EXPIRED_TOKEN: "Invalid or expired token",
  TOKEN_MISSING_EMAIL: "Token missing email claim",
  TOKEN_EXPIRED_SIGN_IN: "Invalid or expired token. Please sign in again.",
  UPLOAD_NOT_CONFIGURED:
    "Upload feature is not configured. Contact administrator.",
} as const;

export const StateErrorMessages = {
  DB_NOT_CONNECTED: "Database not connected",
  COMBINED_PROCESSOR_NOT_INITIALIZED: "Combined processor not initialized",
} as const;

export type AuthErrorMessage =
  (typeof AuthErrorMessages)[keyof typeof AuthErrorMessages];
