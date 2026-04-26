/**
 * Plain-HTTP error envelope emitted by the backend routes.
 *
 * Canonical shape:
 *   { detail: string | { code, details? }, code?: string,
 *     validation_issues?: ZodIssue[] }
 *
 * `detail` carries the human-readable message (string) or a structured
 * `{code, details}` object for typed errors (409/422). The optional
 * top-level `code` field lets callers dispatch on a stable machine string
 * without branching on `typeof detail` — used by the RFC 8628 device-flow
 * poller, for example, which reads `code === "authorization_pending"`.
 * `validation_issues` carries Zod's issue array for 422s, so the structured
 * per-field error list can ride alongside the string `detail` without
 * breaking the type contract of `detail`.
 *
 * Every 4xx/5xx response in the backend must parse with
 * `ApiErrorEnvelopeSchema`; the drift test in
 * `services/backend/src/shared/error-responses.drift.test.ts` enforces
 * that no route file hand-rolls a different shape.
 */
import { z } from "zod";

export const StructuredErrorDetailSchema = z.object({
  code: z.string(),
  // Optional human-readable message that rides alongside the machine
  // `code`. The CLI's `extractApiErrorMessage` reads this in priority
  // order (`detail.message` first, then `detail.code`), so populating
  // it lets agents surface a useful sentence instead of an opaque
  // taxonomy token. Keep messages action-bearing (see
  // `services/backend/AGENTS.md` § Error message discipline).
  message: z.string().optional(),
  details: z.record(z.string(), z.unknown()).optional(),
});

export type StructuredErrorDetail = z.infer<typeof StructuredErrorDetailSchema>;

/**
 * Single Zod issue as it appears on `ZodError.issues`. We intentionally
 * model it loosely (record of unknown values) — contracts should not
 * depend on Zod's internal issue types, and consumers only care that the
 * array is present and serializable.
 */
export const ValidationIssueSchema = z.record(z.string(), z.unknown());

export type ValidationIssue = z.infer<typeof ValidationIssueSchema>;

export const ApiErrorEnvelopeSchema = z.object({
  detail: z.union([z.string(), StructuredErrorDetailSchema]),
  code: z.string().optional(),
  validation_issues: z.array(ValidationIssueSchema).optional(),
  // Optional free-form hint string for LLM/CLI callers that want a one-
  // line nudge alongside the structured `validation_issues[]` (e.g. the
  // canonical keys for an endpoint). Set by callers that pass `{ hint }`
  // into `validateQuery`; absent on most envelopes.
  hint: z.string().optional(),
});

export type ApiErrorEnvelope = z.infer<typeof ApiErrorEnvelopeSchema>;
