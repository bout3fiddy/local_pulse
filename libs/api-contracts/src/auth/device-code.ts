/**
 * Device Authorization Grant (RFC 8628) wire contracts for the
 * `localpulse auth login --device` flow.
 *
 * The CLI POSTs `/api/auth/device/code` to start a pairing, prints the
 * `user_code` to its operator, and polls `/api/auth/device/token` until
 * the operator has approved the pairing in a browser at
 * `verification_uri_complete`. The browser-side approval click POSTs to
 * `/api/auth/device/approve` with a Hanko JWT.
 *
 * Constants and schemas live here so backend routes, the CLI client, the
 * SPA approval card, the manifest builder, and the wire-contract tests
 * all import from a single source — drift fails the build.
 */
import { z } from "zod";

import { ApiErrorEnvelopeSchema } from "../error/http-envelope";

export const DEVICE_CODE_PATHS = {
  CODE: "/api/auth/device/code",
  TOKEN: "/api/auth/device/token",
  APPROVE: "/api/auth/device/approve",
} as const;

export const DEVICE_CODE = {
  // Crockford base32 (no 0/O/1/I) — easy to read aloud, hard to mistype.
  USER_CODE_LENGTH: 8,
  // 10-minute pairing window.
  EXPIRES_IN_SECONDS: 600,
  // RFC 8628 § 3.5 floor; the CLI may back off further on `slow_down`.
  POLL_INTERVAL_SECONDS: 5,
  MAX_POLL_BACKOFF_SECONDS: 30,
  RFC8628_GRANT_TYPE: "urn:ietf:params:oauth:grant-type:device_code",
} as const;

export type DeviceCodeStatus =
  | "pending"
  | "approved"
  | "consumed"
  | "denied"
  | "expired";

// RFC 8628 § 3.2 — initiate response.
export const DeviceCodeResponseSchema = z.object({
  device_code: z.string().min(1),
  user_code: z.string().min(1),
  verification_uri: z.string().url(),
  verification_uri_complete: z.string().url(),
  expires_in: z.number().int().positive(),
  interval: z.number().int().positive(),
});
export type DeviceCodeResponse = z.infer<typeof DeviceCodeResponseSchema>;

// RFC 8628 § 3.4 — token poll request.
export const DeviceTokenRequestSchema = z.object({
  grant_type: z.literal(DEVICE_CODE.RFC8628_GRANT_TYPE),
  device_code: z.string().min(1),
});
export type DeviceTokenRequest = z.infer<typeof DeviceTokenRequestSchema>;

// RFC 8628 § 3.5 — well-known polling errors.
export const DEVICE_TOKEN_ERROR = {
  AUTHORIZATION_PENDING: "authorization_pending",
  SLOW_DOWN: "slow_down",
  ACCESS_DENIED: "access_denied",
  EXPIRED_TOKEN: "expired_token",
} as const;

export const DEVICE_TOKEN_ERROR_VALUES = [
  DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING,
  DEVICE_TOKEN_ERROR.SLOW_DOWN,
  DEVICE_TOKEN_ERROR.ACCESS_DENIED,
  DEVICE_TOKEN_ERROR.EXPIRED_TOKEN,
] as const;

export type DeviceTokenError = (typeof DEVICE_TOKEN_ERROR_VALUES)[number];

/**
 * Poll-error body wrapped inside the canonical HTTP envelope. `code`
 * carries one of the RFC 8628 § 3.5 tokens (`authorization_pending`,
 * `slow_down`, `access_denied`, `expired_token`); `detail` is the
 * operator-readable fallback message. CLI pollers branch on `code`.
 */
export const DeviceTokenErrorBodySchema = ApiErrorEnvelopeSchema.extend({
  code: z.enum(DEVICE_TOKEN_ERROR_VALUES),
});
export type DeviceTokenErrorBody = z.infer<typeof DeviceTokenErrorBodySchema>;

// RFC 8628 § 3.5 — successful token response.
export const DeviceTokenSuccessSchema = z.object({
  access_token: z.string().min(1), // lp_cli_<uuid>_<secret>
  token_type: z.literal("bearer"),
  scope: z.string().optional(),
});
export type DeviceTokenSuccess = z.infer<typeof DeviceTokenSuccessSchema>;

// SPA → backend approval click.
export const DeviceApproveRequestSchema = z.object({
  user_code: z.string().min(1),
});
export type DeviceApproveRequest = z.infer<typeof DeviceApproveRequestSchema>;

export const DeviceApproveResponseSchema = z.object({
  ok: z.literal(true),
  user_code: z.string().min(1),
});
export type DeviceApproveResponse = z.infer<typeof DeviceApproveResponseSchema>;

// Crockford base32 minus 0/O/1/I to avoid look-alike chars when a human
// reads the code off a CLI prompt and types it into a browser.
export const DEVICE_USER_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";

/**
 * Render a `user_code` for display: split into two halves separated by a
 * dash so an 8-char code reads as `ABCD-EFGH`. Used by the CLI prompt and
 * the SPA approval card to keep the same visual format.
 */
export function formatUserCodeForDisplay(userCode: string): string {
  const upper = userCode.toUpperCase();
  if (upper.length !== DEVICE_CODE.USER_CODE_LENGTH) return upper;
  const half = DEVICE_CODE.USER_CODE_LENGTH / 2;
  return `${upper.slice(0, half)}-${upper.slice(half)}`;
}

/**
 * Inverse of `formatUserCodeForDisplay`. Strips dashes and whitespace,
 * upper-cases, so a paste like `abcd-efgh` becomes `ABCDEFGH`.
 */
export function normalizeUserCode(input: string): string {
  return input.replace(/[\s-]/g, "").toUpperCase();
}
