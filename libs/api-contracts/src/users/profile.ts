/**
 * UserProfile — `/api/users/me` response + `/api/users/profile` patch body.
 *
 * DRIFT #5 resolution: `likes_count` is required (always a number), not
 * optional. The backend always emits it; frontend treated it as optional,
 * which is the drift we're closing here.
 */
import { z } from "zod";

export const LikedPosterSchema = z.object({
  poster_id: z.string(),
  title: z.string().nullable(),
  event_datetime: z.string().nullable(),
  location: z.string().nullable(),
  liked_at: z.string(),
});

export type LikedPoster = z.infer<typeof LikedPosterSchema>;

export const UserProfileSchema = z.object({
  id: z.string(),
  email: z.string(),
  display_name: z.string().nullable(),
  avatar_url: z.string().nullable(),
  avatar_path: z.string().nullable().optional(),
  onboarding_prompted_at: z.string().nullable().optional(),
  cities: z.array(z.string()),
  // DRIFT #5: required number (not `.optional()`).
  likes_count: z.number().int().min(0),
  likes: z.array(LikedPosterSchema),
});

export type UserProfile = z.infer<typeof UserProfileSchema>;

/** `PUT /api/users/profile` request body. */
export const ProfilePatchSchema = z
  .object({
    display_name: z.string().optional(),
    cities: z.array(z.string()).optional(),
    avatar_path: z.string().nullable().optional(),
    onboarding_prompted_at: z.string().nullable().optional(),
  })
  .strict();

export type ProfilePatch = z.infer<typeof ProfilePatchSchema>;

/** `PUT /api/users/profile` response (partial echo of the row). */
export const ProfilePatchResponseSchema = z.object({
  display_name: z.string().nullable(),
  avatar_url: z.string().nullable(),
  avatar_path: z.string().nullable().optional(),
  cities: z.array(z.string()),
  onboarding_prompted_at: z.string().nullable().optional(),
});

export type ProfilePatchResponse = z.infer<typeof ProfilePatchResponseSchema>;
