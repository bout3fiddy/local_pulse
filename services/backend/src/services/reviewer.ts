/**
 * Reviewer allow-list helpers. Port of the reviewer-specific branch of
 * `public_runtime/api/reviewer_routes.py:_require_reviewer` — same
 * allowlist policy as `require_allowed_email` but pointed at
 * `REVIEWER_ALLOWED_EMAILS` instead of the upload list.
 */

import { getSettings } from "../config/env";
import {
  EmailAllowlistError,
  requireAllowedEmail,
} from "../shared/email-allowlist";

const REVIEWER_FORBIDDEN_DETAIL =
  "Reviewer access is not enabled for this account";

/** Normalize *email*, returning true when the reviewer allowlist permits it. */
export function isReviewerAllowed(email: string): boolean {
  try {
    requireAllowedEmail(email, {
      rawAllowlist: getSettings().reviewer.allowedEmails,
      forbiddenDetail: REVIEWER_FORBIDDEN_DETAIL,
    });
    return true;
  } catch (err) {
    if (err instanceof EmailAllowlistError) return false;
    throw err;
  }
}

/**
 * Throw an `EmailAllowlistError` (403/503) if the caller is not a
 * registered reviewer. Used on the feedback-submit path where we must
 * surface a specific HTTP status to the client.
 */
export function requireReviewer(email: string): string {
  return requireAllowedEmail(email, {
    rawAllowlist: getSettings().reviewer.allowedEmails,
    forbiddenDetail: REVIEWER_FORBIDDEN_DETAIL,
  });
}
