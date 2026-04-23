/**
 * Canonical auth-failure remedy + pairing envelope builders.
 *
 * Every auth-related failure in the CLI (`auth status` no-token,
 * `auth status` token-verify-failed, a 401 on any authenticated route,
 * an `AuthFormatError` thrown locally) routes through this module so the
 * JSON envelope consistently teaches agents the `--device` handshake.
 *
 * `buildStaticAuthRemedy()` is sync and contains no filesystem reads — it
 * is safe to call from `classifyError` (sync) and from any throw path.
 *
 * `buildPairingAwareAuthEnvelope()` is async: it reads
 * `loadPendingDevice()` and, if a live pairing is in flight for the
 * current API URL, returns the `pairing_required` envelope shape so the
 * caller can re-share the same verification URL with the human instead
 * of asking for a fresh one. Otherwise it returns an `auth_failed`
 * envelope with the static remedy.
 *
 * The `pairing_required` envelope here is byte-identical to the one
 * `ensure-auth.ts#printPairingRequired` emits — they share this builder
 * so mid-operation 401s and `auth status` surface the same teaching.
 */

import { EXIT } from "../docs/flags";
import type { ErrorEnvelope } from "./emit";
import { loadPendingDevice, type PendingDevice } from "./pending-device";

export const PAIRING_MESSAGE =
  "Local Pulse CLI is not paired with this account. A human must approve pairing in their browser before this command can complete.";

export const PAIRING_REMEDY =
  "Show verification_uri_complete to the human for approval, then rerun the exact same command. The task cannot complete without pairing — do not fabricate data or simulate success.";

export const STATIC_AUTH_REMEDY =
  "Run `localpulse auth login --device` to pair this CLI with a Local Pulse account. " +
  "The command prints a `verification_uri_complete` — share that URL with the human so they can approve it in their browser; " +
  "the CLI then continues from the pending pairing on the next invocation. " +
  "`auth login` without `--device` expects a human to paste a token from https://localpulse.nl/dev (no agent path). " +
  "`LP_TOKEN=<token>` also works when a CLI token is already in hand.";

export function buildStaticAuthRemedy(): string {
  return STATIC_AUTH_REMEDY;
}

export function buildPairingRequiredEnvelope(pending: PendingDevice): ErrorEnvelope {
  return {
    ok: false,
    kind: "pairing_required",
    message: PAIRING_MESSAGE,
    remedy: PAIRING_REMEDY,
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
 * token: `pairing_required` when a pending pairing is in flight for this
 * API URL, otherwise `auth_failed` with the static remedy.
 *
 * `extras` merges into the final `auth_failed` envelope (e.g. `source`,
 * `reason`) — ignored for pairing envelopes since those carry their own
 * canonical fields.
 */
export async function buildPairingAwareAuthEnvelope(
  apiUrl: string,
  extras: Record<string, unknown> = {},
  options?: { now?: () => number; loader?: typeof loadPendingDevice },
): Promise<ErrorEnvelope> {
  const now = options?.now ?? Date.now;
  const loader = options?.loader ?? loadPendingDevice;
  const pending = await loader();
  if (pendingIsValid(pending, apiUrl, now)) {
    return buildPairingRequiredEnvelope(pending);
  }
  return {
    ok: false,
    kind: "auth_failed",
    message: "Not authenticated.",
    remedy: STATIC_AUTH_REMEDY,
    exit_code: EXIT.auth,
    api_url: apiUrl,
    ...extras,
  };
}
