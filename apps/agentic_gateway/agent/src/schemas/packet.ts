import { z } from 'zod';

export const VenueDataSchema = z
  .object({
    name: z.string().optional(),
    address: z.string().optional(),
    place_id: z.string().optional(),
    google_maps_uri: z.string().url().optional(),
    provider: z.string().optional()
  })
  .passthrough();

export const PosterPatchSchema = z
  .object({
    uploaded_by: z.string().email().optional(),
    published: z.boolean().optional(),
    region: z.string().optional(),
    website_url: z.string().url().optional(),
    website_source: z.string().optional(),
    website_content: z.string().optional(),
    user_provided_url: z.string().url().optional(),
    user_provided_urls: z.array(z.string().url()).optional(),
    location_hint: z.string().optional(),
    extra_context: z.string().optional(),
    ticketing_url: z.string().url().optional(),
    venue_data: VenueDataSchema.optional(),
    enrichment_providers: z.array(z.string()).optional()
  })
  .passthrough();

export const VisionPatchSchema = z
  .object({
    vision_model: z.string().optional(),
    vision_result: z.record(z.any()).default({}),
    context_document: z.string().optional(),
    extracted_events: z.array(z.record(z.any())).optional(),
    extracted_entities: z.array(z.record(z.any())).optional(),
    processing_time: z.number().optional(),
    is_safe: z.boolean().optional(),
    rejection_reason: z.string().optional(),
    rejection_details: z.record(z.any()).optional()
  })
  .passthrough();

export const CompiledPatchSchema = z
  .object({
    compiled_pulse_script: z.string(),
    search_blob: z.record(z.any()).optional(),
    region: z.string().optional(),
    published: z.boolean().optional()
  })
  .passthrough();

export const AgenticPacketSchema = z
  .object({
    poster_id: z.string(),
    actor_email: z.string().email().optional(),
    poster: PosterPatchSchema.optional(),
    vision: VisionPatchSchema.optional(),
    events: z.array(z.record(z.any())).optional(),
    entities: z.array(z.record(z.any())).optional(),
    compiled: CompiledPatchSchema.optional(),
    mode: z.enum(['merge', 'overwrite']).default('merge'),
    replace_events: z.boolean().default(true),
    replace_entities: z.boolean().default(true),
    notes: z.string().optional(),
    run_id: z.string().optional()
  })
  .passthrough();

export type AgenticPacket = z.infer<typeof AgenticPacketSchema>;

export function buildPacketBase(posterId: string, actorEmail: string, runId: string): AgenticPacket {
  return {
    poster_id: posterId,
    actor_email: actorEmail,
    run_id: runId
  };
}
