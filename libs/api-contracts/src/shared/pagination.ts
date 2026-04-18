/**
 * Cursor pagination contract. The backend is cursor-based: callers pass an
 * opaque base64url cursor string and get `next_cursor` back.
 */
import { z } from "zod";

/** Base64url-safe opaque cursor string. */
export const CursorSchema = z
  .string()
  .min(1)
  .max(2048)
  .regex(/^[A-Za-z0-9_-]+={0,2}$/, "cursor must be base64url");

export type Cursor = z.infer<typeof CursorSchema>;
