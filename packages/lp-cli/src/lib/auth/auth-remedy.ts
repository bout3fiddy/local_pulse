/**
 * Canonical auth-failure envelope builders.
 *
 * Every auth-related failure in the CLI (`auth status` no-token,
 * `auth status` token-verify-failed, a 401 on any authenticated route,
 * an `AuthFormatError` thrown locally) routes through this module so
 * the JSON envelope consistently points the caller at the `--device`
 * handshake.
 *
 * `buildPairingAwareAuthEnvelope()` is async: it reads
 * `loadPendingDevice()` and, if a live pairing is in flight for the
 * current API URL, returns an `auth_device_pairing_required` envelope
 * so the caller can re-share the same verification URL with the human
 * instead of asking for a fresh one. Otherwise it returns an
 * `auth_required` envelope pointing at `auth login --device`.
 */

import { EXIT } from "../../docs/flags";
import { authLoginNextAction, type FailureEnvelope } from "../emit";
import { loadPendingDevice, type PendingDevice } from "./pending-device";

const PAIRING_REQUIRED_MESSAGE =
  "Local Pulse CLI is not paired with this account. A human must approve pairing in their browser before this command can complete.";

export function buildPairingRequiredEnvelope(
  pending: PendingDevice,
): FailureEnvelope {
  return {
    status: "failure",
    code: "auth_device_pairing_required",
    message: PAIRING_REQUIRED_MESSAGE,
    next_action: {
      action: "pair_device",
      user_code: pending.user_code,
      verification_uri: pending.verification_uri,
      verification_uri_complete: pending.verification_uri_complete,
      expires_at: pending.expires_at,
      interval_seconds: pending.interval,
    },
    exit_code: EXIT.pairing,
    user_code: pending.user_code,
    verification_uri: pending.verification_uri,
    verification_uri_complete: pending.verification_uri_complete,
    expires_at: pending.expires_at,
    interval: pending.interval,
  };
}

/** Is `pending` still usable for `apiUrl`? Mirrors ensure-auth.ts logic. */
export function pendingIsValid(
  pending: PendingDevice | null,
  apiUrl: string,
  now: () => number = Date.now,
): pending is PendingDevice {
  if (!pending) return false;
  if (pending.api_url !== apiUrl) return false;
  return new Date(pending.expires_at).getTime() > now();
}

/**
 * Build the right auth-failure envelope for a command that has no valid
 * token: `auth_device_pairing_required` when a pending pairing is in
 * flight for this API URL, otherwise `auth_required` pointing at
 * `auth login --device`.
 *
 * `extras` merges into the final `auth_required` envelope (e.g. `source`,
 * `reason`) — ignored for pairing envelopes since those carry their own
 * canonical fields.
 */
export async function buildPairingAwareAuthEnvelope(
  apiUrl: string,
  extras: Record<string, unknown> = {},
  options?: { now?: () => number; loader?: typeof loadPendingDevice },
): Promise<FailureEnvelope> {
  const now = options?.now ?? Date.now;
  const loader = options?.loader ?? loadPendingDevice;
  const pending = await loader();
  if (pendingIsValid(pending, apiUrl, now)) {
    return buildPairingRequiredEnvelope(pending);
  }
  return {
    status: "failure",
    code: "auth_required",
    message: "Not authenticated.",
    next_action: authLoginNextAction(),
    exit_code: EXIT.auth,
    api_url: apiUrl,
    ...extras,
  };
}
