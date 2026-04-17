/**
 * Reviewer mode status — `GET /api/reviewer/status`.
 */
import { z } from "zod";

export const ReviewerStatusSchema = z.object({
  is_reviewer: z.boolean(),
});

export type ReviewerStatus = z.infer<typeof ReviewerStatusSchema>;
