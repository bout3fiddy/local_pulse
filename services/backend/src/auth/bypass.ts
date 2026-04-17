/**
 * LOCAL_MODE / AUTH_BYPASS gate.
 *
 * Mirrors `shared/auth._auth_bypass_active` + `get_auth_bypass_user`. When
 * bypass is active, the auth middleware attaches a synthetic dev user
 * instead of verifying the Authorization header.
 *
 * Safety guardrail: refuse bypass unless LOCAL_MODE is set — matches the
 * Python `_validate_auth_bypass_safety` behavior.
 */

import { getSettings } from "../config/env";

export interface BypassUser {
  readonly id: string;
  readonly email: string;
  readonly userMetadata: { readonly authBypass: true };
}

let warningEmitted = false;

function bypassActive(): boolean {
  const settings = getSettings();
  if (!settings.dev.authBypass) return false;
  // Disallow bypass inside tests unless opted in explicitly.
  if (settings.runtime.isTestEnv && !settings.dev.authBypassInTests) {
    return false;
  }
  return true;
}

function assertBypassSafety(): void {
  const settings = getSettings();
  if (!settings.dev.authBypass) return;
  if (!settings.dev.localMode) {
    throw new Error(
      "SECURITY ERROR: AUTH_BYPASS=true is set but LOCAL_MODE is not enabled. " +
        "Either disable AUTH_BYPASS or set LOCAL_MODE=true.",
    );
  }
  if (!warningEmitted) {
    console.warn(
      "SECURITY WARNING: Auth bypass is ACTIVE (LOCAL_MODE). All requests " +
        "are treated as authenticated with the local bypass user.",
    );
    warningEmitted = true;
  }
}

export function getAuthBypassUser(): BypassUser | null {
  if (!bypassActive()) return null;
  assertBypassSafety();
  const settings = getSettings();
  if (!settings.dev.authBypassUserEmail || !settings.dev.authBypassUserId) {
    throw new Error(
      "AUTH_BYPASS_USER_EMAIL and AUTH_BYPASS_USER_ID must be set when AUTH_BYPASS=true.",
    );
  }
  return {
    id: settings.dev.authBypassUserId,
    email: settings.dev.authBypassUserEmail,
    userMetadata: { authBypass: true },
  };
}

export function resetBypassWarningForTesting(): void {
  warningEmitted = false;
}
