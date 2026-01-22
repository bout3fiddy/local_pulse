import { z } from 'zod';

export const VisionNormalizedSchema = z
  .object({
    poster_text: z.string().default(''),
    vision_context: z.record(z.any()).default({}),
    events: z.array(z.record(z.any())).default([]),
    entities: z.array(z.record(z.any())).default([]),
    website: z
      .object({
        url: z.string().url().optional(),
        source: z.string().optional(),
        other_urls: z.array(z.string().url()).optional()
      })
      .optional(),
    moderation: z
      .object({
        is_safe: z.boolean().default(true),
        rejection_reason: z.string().optional(),
        rejection_details: z.record(z.any()).optional()
      })
      .default({ is_safe: true }),
    notes: z.string().optional()
  })
  .passthrough();

export type VisionNormalized = z.infer<typeof VisionNormalizedSchema>;
