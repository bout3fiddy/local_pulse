/**
 * CLI info response — `GET /api/cli/info`.
 *
 * Keep this payload lean — installed CLI clients parse it with the
 * shipped `parseCliInfoResult`, so additions must be strictly additive.
 */
import { z } from "zod";

export const CliInfoLinksSchema = z.object({
  onboarding_url: z.string(),
  website_url: z.string(),
});

export const CliInfoSchema = z.object({
  version: z.string(),
  mode: z.literal("read_write"),
  surface: z.literal("rest"),
  links: CliInfoLinksSchema,
});

export type CliInfo = z.infer<typeof CliInfoSchema>;
