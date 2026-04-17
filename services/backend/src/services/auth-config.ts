/**
 * Auth-config payload builder. Port of
 * `src/local_pulse/shared/auth_config.py` + `public_runtime/config.get_auth_config_values`.
 *
 * Produces the byte-shape expected by `services/public-runtime/src/stores/auth.ts`:
 * - Always includes `provider` + `provider_config`.
 * - Adds bypass fields only when a bypass user is active.
 */

import type { AuthConfig } from "@localpulse/api-contracts";

import { getAuthBypassUser, type BypassUser } from "../auth/bypass";
import { getSettings } from "../config/env";

export interface AuthConfigValues {
  readonly provider: string;
  readonly providerConfig: Record<string, unknown>;
}

/**
 * Build runtime auth-config values from settings. Mirrors
 * `auth_config_values_from_settings` in Python.
 */
export function authConfigValuesFromSettings(): AuthConfigValues {
  const settings = getSettings();
  const providerConfig: Record<string, unknown> = {};
  if (settings.hanko.provider === "hanko" && settings.hanko.apiUrl) {
    providerConfig.api_url = settings.hanko.apiUrl;
  }
  return {
    provider: settings.hanko.provider,
    providerConfig,
  };
}

/**
 * Build the auth-config response payload for runtime clients.
 * Mirrors `build_auth_config_payload` in Python.
 */
export function buildAuthConfigPayload(
  values: AuthConfigValues,
  bypassUser: BypassUser | null,
  bypassToken: string | null,
): AuthConfig {
  const payload: AuthConfig = {
    provider: values.provider,
    provider_config: values.providerConfig,
  };
  if (!bypassUser) {
    return payload;
  }
  return {
    ...payload,
    auth_bypass: true,
    auth_bypass_user: {
      id: String(bypassUser.id ?? ""),
      email: String(bypassUser.email ?? ""),
    },
    auth_bypass_token: bypassToken,
  };
}

/**
 * Compose the full auth-config payload from current settings + bypass state.
 * Single call site for the `GET /api/auth/config` handler.
 */
export function getAuthConfigPayload(): AuthConfig {
  const values = authConfigValuesFromSettings();
  const bypassUser = getAuthBypassUser();
  const bypassToken = getSettings().dev.authBypassToken;
  return buildAuthConfigPayload(values, bypassUser, bypassToken);
}
