/**
 * Plain-HTTP error envelope emitted by the FastAPI routes.
 *
 * Two shapes:
 *   1. simple: `{ detail: "human string" }`
 *   2. structured (409/422 etc): `{ detail: { code, details } }`
 *
 * Callers inspect `typeof parsed.detail` to branch.
 */
import { z } from "zod";

export const StructuredErrorDetailSchema = z.object({
  code: z.string(),
  details: z.record(z.string(), z.unknown()).optional(),
});

export type StructuredErrorDetail = z.infer<typeof StructuredErrorDetailSchema>;

export const ApiErrorEnvelopeSchema = z.object({
  detail: z.union([z.string(), StructuredErrorDetailSchema]),
});

export type ApiErrorEnvelope = z.infer<typeof ApiErrorEnvelopeSchema>;
