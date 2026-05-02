/**
 * Canonical pricing shape — single source of truth for draft input,
 * PATCH input, and read output. Two derivations:
 *
 *   - `PricingSchema` — strict object, every field optional. Used for
 *     draft `pricing` and PATCH `pricing`. Strict so unknown keys raise
 *     400 instead of silently writing junk to the `pricing` jsonb.
 *
 *   - `PricingSummarySchema` — extends the canonical shape with
 *     `min`/`max` (search-blob derived) and is `.passthrough()` so
 *     historical rows that carry extra keys still deserialize. Used for
 *     read shapes (`EventSummary.pricing`, CLI editable read).
 *
 * `free` and `price_unknown` are optional on the wire; parse coerces
 * absent to `false` so consumers can rely on booleans. The three
 * mutually-exclusive states are: free, paid (with amount), and
 * price_unknown — see § pricing in the editorial charter.
 */
import { z } from "zod";

const PRICING_BASE_SHAPE = {
  free: z.boolean().default(false),
  amount: z.number().min(0).nullable().optional(),
  currency: z.string().max(8).nullable().optional(),
  price_unknown: z.boolean().default(false),
};

export const PricingSchema = z
  .object(PRICING_BASE_SHAPE)
  .strict()
  .superRefine((value, ctx) => {
    if (value.free === true && typeof value.amount === "number" && value.amount > 0) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["amount"],
        message: `\`pricing.free: true\` contradicts \`pricing.amount: ${value.amount}\`. Either set \`free: false\` or drop \`amount\`.`,
      });
    }
    if (value.price_unknown === true && value.free === true) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["price_unknown"],
        message:
          "`pricing.price_unknown: true` contradicts `pricing.free: true`. A free event isn't price-unknown — set one or the other.",
      });
    }
    if (
      value.price_unknown === true &&
      typeof value.amount === "number" &&
      value.amount > 0
    ) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["price_unknown"],
        message: `\`pricing.price_unknown: true\` contradicts \`pricing.amount: ${value.amount}\`. If you know the amount, drop \`price_unknown\`; if you don't, drop \`amount\`.`,
      });
    }
  });
export type Pricing = z.infer<typeof PricingSchema>;

export const PricingSummarySchema = z
  .object({
    ...PRICING_BASE_SHAPE,
    // Read path stays tolerant so historical jsonb rows continue to
    // deserialize: drop the write-side `.min(0)` on `amount` and
    // `.max(8)` on `currency`, accept numeric `min`/`max` search-blob
    // keys, and `.passthrough()` any other legacy keys below.
    amount: z.number().nullable().optional(),
    currency: z.string().nullable().optional(),
    min: z.number().optional(),
    max: z.number().optional(),
  })
  .passthrough();
export type PricingSummary = z.infer<typeof PricingSummarySchema>;
