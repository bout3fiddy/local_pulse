/**
 * Avatar upload response — `POST /api/users/avatar`.
 */
import { z } from "zod";

export const AvatarResponseSchema = z.object({
  avatar_path: z.string(),
  avatar_url: z.string(),
});

export type AvatarResponse = z.infer<typeof AvatarResponseSchema>;
