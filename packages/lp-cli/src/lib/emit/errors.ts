import { CliApiError } from "../wire/api-response";

/**
 * Thrown from auth flows where the failure mode is structurally about
 * authentication (missing token, bad format, interactive prompt declined
 * in non-TTY). `classifyError` detects this class explicitly and emits
 * an `auth_required` envelope — replaces the fragile `/\btoken\b/i`
 * message-regex heuristic that could demote unrelated errors.
 */
export class AuthFormatError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "AuthFormatError";
  }
}

/**
 * Non-RFC failures that surface from the device-code polling path
 * (e.g. "Maximum active CLI tokens reached" → 409). Carries the HTTP
 * status so the envelope keeps the backend's distinction (4xx vs 5xx).
 */
export class DevicePairingError extends CliApiError {
  constructor(message: string, httpStatus: number) {
    super(message, { httpStatus });
    this.name = "DevicePairingError";
  }
}
