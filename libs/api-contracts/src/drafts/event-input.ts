/**
 * Structural CLI-input schema. The CLI accepts this shape via
 * `event.json`; the backend persists `EventDraftData` (flat
 * description). The input shape uses a nested
 * `description: {intro, lineup_focus, experience_focus}` block which
 * the CLI flattens into the wire shape via `mapInputToWire` at the
 * request boundary.
 *
 * This module owns the **structural** contract — field names, types,
 * length caps, and `.strict()` unknown-field rejection — so both the
 * CLI's runtime validator and the backend's
 * `/.well-known/localpulse/event-schema.json` route derive from one
 * source. Sentence-count refinements (1–2 sentences for `intro`, ≤4
 * sentences for body slots) live in the CLI's `validateEventInput`
 * because JSON Schema cannot express them and Intl.Segmenter is
 * runtime-only.
 *
 * `/.well-known/localpulse/event-example.json` is generated against
 * this shape (`libs/api-contracts/src/docs/event-example.ts`); the
 * served `event-schema.json` is generated from this shape; the two
 * well-known surfaces stay in lock-step.
 */

import { z } from "zod";

import {
  EventDraftDataObjectSchema,
  MAX_DESCRIPTION_LENGTH,
  MAX_DESCRIPTION_PARAGRAPH_LENGTH,
} from "./event-draft-data";

/** The three description slots, structural shape only. The intro
 * caps at the wire `description` length (since `mapInputToWire` puts
 * it there); body slots cap at the wire paragraph length. */
export const EventDescriptionBlockObjectSchema = z
  .object({
    intro: z.string().min(1).max(MAX_DESCRIPTION_LENGTH),
    lineup_focus: z.string().min(1).max(MAX_DESCRIPTION_PARAGRAPH_LENGTH),
    experience_focus: z.string().min(1).max(MAX_DESCRIPTION_PARAGRAPH_LENGTH),
  })
  .strict();

export type EventDescriptionBlock = z.infer<
  typeof EventDescriptionBlockObjectSchema
>;

/** CLI input event shape: the wire shape minus flat description fields,
 * plus the required nested description block. `.strict()` rejects
 * unknown root fields so legacy flat-shape inputs surface a clear
 * migration error from the CLI's `validateEventInput`. */
export const EventInputObjectSchema = EventDraftDataObjectSchema
  .omit({ description: true, description_paragraphs: true })
  .extend({ description: EventDescriptionBlockObjectSchema })
  .strict();

export type EventInput = z.infer<typeof EventInputObjectSchema>;
