/**
 * Authenticated user — returned from `/api/users/me` basics and the
 * in-memory session.
 */
import { z } from "zod";

export const AuthUserSchema = z.object({
  id: z.string(),
  email: z.string(),
  created_at: z.string().optional(),
  last_sign_in_at: z.string().nullable().optional(),
});

export type AuthUser = z.infer<typeof AuthUserSchema>;

/** Token session held by the SPA auth store. */
export const AuthSessionSchema = z.object({
  access_token: z.string(),
  expires_at: z.number(),
});

export type AuthSession = z.infer<typeof AuthSessionSchema>;
