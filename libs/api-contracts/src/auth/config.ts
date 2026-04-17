/**
 * Auth config — `GET /api/auth/config`. Mirrors
 * `src/local_pulse/shared/auth_config.py:build_auth_config_payload`.
 *
 * Provider is currently always `"hanko"` in production but we keep the
 * field as a string so the contract doesn't tighten before the backend
 * does. Bypass fields appear only when dev-mode bypass is active.
 */
import { z } from "zod";

export const AuthBypassUserSchema = z.object({
  id: z.string(),
  email: z.string(),
});

export type AuthBypassUser = z.infer<typeof AuthBypassUserSchema>;

export const AuthConfigSchema = z.object({
  provider: z.string(),
  provider_config: z.record(z.string(), z.unknown()),
  auth_bypass: z.boolean().optional(),
  auth_bypass_user: AuthBypassUserSchema.nullable().optional(),
  auth_bypass_token: z.string().nullable().optional(),
});

export type AuthConfig = z.infer<typeof AuthConfigSchema>;
