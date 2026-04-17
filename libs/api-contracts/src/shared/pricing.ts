/**
 * Shared pricing shape — mirrors
 * `src/local_pulse/ingestion/core/event_draft_data.py:Pricing`.
 *
 * Both draft input and surfaced event summary/detail use this shape.
 * `amount` is a non-negative number when present; `currency` is a short
 * ISO/currency string; `free` defaults to false (caller elides when unknown).
 */
import { z } from "zod";

export const PricingSchema = z
  .object({
    free: z.boolean().default(false),
    amount: z.number().min(0).nullable().optional(),
    currency: z.string().max(8).nullable().optional(),
  })
  .strict();

export type Pricing = z.infer<typeof PricingSchema>;

/**
 * Event summary payloads carry an extended pricing shape (search_blob derived)
 * with optional min/max. Keep tolerant: any combination is permitted.
 */
export const PricingSummarySchema = z
  .object({
    free: z.boolean().optional(),
    amount: z.number().optional(),
    min: z.number().optional(),
    max: z.number().optional(),
    currency: z.string().optional(),
  })
  .passthrough();

export type PricingSummary = z.infer<typeof PricingSummarySchema>;
