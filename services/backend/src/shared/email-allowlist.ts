/**
 * Helpers for authenticated-email allowlists. Port of
 * `shared/email_allowlist.py`.
 *
 * Policy:
 *   - Unset / empty → fail-closed (503)
 *   - "*"            → open access for all authenticated users
 *   - "a@b,c@d"      → listed emails only
 *
 * The caller is responsible for turning the thrown error into an HTTP
 * response via the normal error-handling middleware.
 */

import { AuthErrorMessages } from "./error-messages";

const WILDCARD = "*";

export class EmailAllowlistError extends Error {
  readonly statusCode: 403 | 503;

  constructor(message: string, statusCode: 403 | 503) {
    super(message);
    this.name = "EmailAllowlistError";
    this.statusCode = statusCode;
  }
}

function parseAllowedEmails(rawAllowlist: string | null | undefined): Set<string> {
  if (!rawAllowlist) return new Set();
  return new Set(
    rawAllowlist
      .split(",")
      .map((entry) => entry.trim().toLowerCase())
      .filter((entry) => entry.length > 0),
  );
}

export interface RequireAllowedEmailOptions {
  readonly rawAllowlist: string | null | undefined;
  readonly forbiddenDetail?: string;
}

/**
 * Validate that *email* is permitted by *rawAllowlist*. Returns the
 * normalized email on success. Throws EmailAllowlistError on failure so the
 * caller can translate to 403/503.
 */
export function requireAllowedEmail(
  email: string,
  options: RequireAllowedEmailOptions,
): string {
  const { rawAllowlist } = options;
  const forbiddenDetail =
    options.forbiddenDetail ?? "Upload access is not enabled for this account";
  const allowed = parseAllowedEmails(rawAllowlist);
  const normalized = email.trim().toLowerCase();

  if (allowed.size === 0) {
    throw new EmailAllowlistError(
      AuthErrorMessages.UPLOAD_NOT_CONFIGURED,
      503,
    );
  }
  if (allowed.has(WILDCARD)) {
    return normalized;
  }
  if (!allowed.has(normalized)) {
    throw new EmailAllowlistError(forbiddenDetail, 403);
  }
  return normalized;
}
