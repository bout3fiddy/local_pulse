/**
 * CLI info response — `GET /api/cli/info`.
 *
 * NOTE: WP-01 removed the `ingest_directives_version` field — do not
 * reintroduce it. Keep this schema aligned with `cli_read_routes.py`.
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
