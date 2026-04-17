/**
 * Reviewer feedback — `POST /api/reviewer/feedback`.
 * Mirrors `ReviewerFeedbackPayload` from
 * `services/public-runtime/src/lib/api/reviewer.ts`.
 */
import { z } from "zod";

export const BreadcrumbEntrySchema = z.object({
  t: z.number(),
  type: z.enum(["click", "navigate", "scroll"]),
  url: z.string().optional(),
  selector: z.string().optional(),
  text: z.string().optional(),
  y: z.number().optional(),
});

export type BreadcrumbEntry = z.infer<typeof BreadcrumbEntrySchema>;

export const ReviewerFeedbackSchema = z.object({
  page_url: z.string(),
  element_selector: z.string().nullable(),
  element_tag: z.string().nullable(),
  element_text: z.string().nullable(),
  click_x: z.number(),
  click_y: z.number(),
  viewport_width: z.number(),
  viewport_height: z.number(),
  comment: z.string(),
  breadcrumbs: z.array(BreadcrumbEntrySchema).optional(),
  user_agent: z.string().optional(),
  screen_width: z.number().optional(),
  screen_height: z.number().optional(),
  device_pixel_ratio: z.number().optional(),
});

export type ReviewerFeedback = z.infer<typeof ReviewerFeedbackSchema>;

export const ReviewerFeedbackResponseSchema = z.object({
  id: z.string(),
  created_at: z.string(),
});

export type ReviewerFeedbackResponse = z.infer<typeof ReviewerFeedbackResponseSchema>;
