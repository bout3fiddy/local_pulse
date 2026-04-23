/**
 * CLI edit — `GET /api/cli/events/{poster_id}/editable`.
 *
 * Ported from `packages/lp-cli/src/lib/cli-read-types.ts`. Stays a read
 * shape: every field is nullable and represents the current persisted
 * state that the CLI `edit` command starts from.
 */
import { z } from "zod";

import { PricingSummarySchema } from "../shared/pricing";

export const EditableEntitySchema = z.object({
  entity_id: z.number().int(),
  name: z.string(),
  entity_type: z.string(),
  description: z.string().nullable(),
  event_role: z.string().nullable(),
  links: z.array(z.object({ type: z.string(), url: z.string() })).nullable(),
});

export type EditableEntity = z.infer<typeof EditableEntitySchema>;

export const EditableEventFieldsSchema = z.object({
  title: z.string().nullable(),
  description: z.string().nullable(),
  event_datetime: z.string().nullable(),
  event_datetimes: z.array(z.string()).nullable(),
  ticketing_url: z.string().nullable(),
  pricing: PricingSummarySchema.nullable(),
  is_cancelled: z.boolean(),
  is_sold_out: z.boolean(),
  is_postponed: z.boolean(),
  tags: z.array(z.string()).nullable(),
  event_type: z.string().nullable(),
  venue_city: z.string().nullable(),
  description_paragraphs: z.array(z.string()).nullable(),
  lineup_text: z.string().nullable(),
  embed_urls: z
    .array(
      z.object({
        url: z.string(),
        platform: z.string(),
        context: z.string().optional(),
      }),
    )
    .nullable(),
  entities: z.array(EditableEntitySchema).nullable(),
});

export type EditableEventFields = z.infer<typeof EditableEventFieldsSchema>;

export const EditableMediaItemSchema = z.object({
  id: z.string(),
  poster_id: z.string(),
  media_type: z.string(),
  sort_order: z.number().int(),
  is_primary: z.boolean(),
  media_url: z.string().nullable(),
  preview_url: z.string().nullable(),
});

export type EditableMediaItem = z.infer<typeof EditableMediaItemSchema>;

export const EditableResultSchema = z.object({
  poster_id: z.string(),
  event: EditableEventFieldsSchema,
  media: z.array(EditableMediaItemSchema),
  endpoints: z.record(z.string(), z.string()),
});

export type EditableResult = z.infer<typeof EditableResultSchema>;
