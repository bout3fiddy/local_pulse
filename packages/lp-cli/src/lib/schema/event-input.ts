/**
 * CLI input schema. Accepts `event.json` files with a nested
 * `description: {intro, lineup_focus, experience_focus}` block; the
 * wire payload (`EventDraftData`) is flattened by `mapInputToWire`
 * before the request is sent. The cross-field refinements
 * (cancel/sold-out/postpone exclusivity) live on the wire schema and
 * re-run after mapping in `_shared.ts` and `drafts lint`.
 */

import { z } from "zod";

import { EventDraftDataObjectSchema } from "@localpulse/api-contracts";

import {
  BODY_MAX_SENTENCES,
  BODY_MIN_SENTENCES,
  INTRO_MAX_SENTENCES,
  INTRO_MIN_SENTENCES,
} from "../audit/event-draft-audit";
import { sentenceCount } from "./sentences";

function inSentenceRange(min: number, max: number) {
  return (text: string): boolean => {
    if (!text.trim()) return false;
    const n = sentenceCount(text);
    return n >= min && n <= max;
  };
}

/**
 * The `description` block — three required slots. Each slot is a single
 * trimmed string with a sentence-count window enforced via
 * `Intl.Segmenter`. See `draft-quality.md` § Description for the
 * editorial designations.
 */
export const DescriptionBlockSchema = z
  .object({
    /**
     * The hook — what the user sees first on the feed card. 1–2
     * sentences. Names the headliner (or event), the venue space, and
     * one concrete fact (song, album, year, scene moment).
     */
    intro: z
      .string()
      .min(1, "intro is required and must be non-empty")
      .refine(
        inSentenceRange(INTRO_MIN_SENTENCES, INTRO_MAX_SENTENCES),
        `intro must be ${INTRO_MIN_SENTENCES}–${INTRO_MAX_SENTENCES} sentences (the hook — name the headliner, the venue space, and one concrete fact). Run \`localpulse drafts guide --section description\`.`,
      ),
    /**
     * Who is playing and why this pairing matters tonight. ≤4 sentences.
     */
    lineup_focus: z
      .string()
      .min(1, "lineup_focus is required and must be non-empty")
      .refine(
        inSentenceRange(BODY_MIN_SENTENCES, BODY_MAX_SENTENCES),
        `lineup_focus must be ${BODY_MIN_SENTENCES}–${BODY_MAX_SENTENCES} sentences (who is playing and why this pairing matters tonight). Run \`localpulse drafts guide --section description\`.`,
      ),
    /**
     * What the night feels like — room/space character, audience
     * format, time arc. ≤4 sentences.
     */
    experience_focus: z
      .string()
      .min(1, "experience_focus is required and must be non-empty")
      .refine(
        inSentenceRange(BODY_MIN_SENTENCES, BODY_MAX_SENTENCES),
        `experience_focus must be ${BODY_MIN_SENTENCES}–${BODY_MAX_SENTENCES} sentences (what the night feels like — room character, audience format, time arc). Run \`localpulse drafts guide --section description\`.`,
      ),
  })
  .strict();

export type DescriptionBlock = z.infer<typeof DescriptionBlockSchema>;

/**
 * The CLI-input event shape: every field on the wire schema except
 * the flat `description` and `description_paragraphs`, plus the
 * required nested `description` block. `.strict()` keeps the wire
 * shape's unknown-field rejection so legacy flat-shape inputs surface
 * a clear error from the schema layer.
 */
export const EventInputObjectSchema = EventDraftDataObjectSchema
  .omit({ description: true, description_paragraphs: true })
  .extend({ description: DescriptionBlockSchema })
  .strict();

export type EventInput = z.infer<typeof EventInputObjectSchema>;

/** Returned by `validateEventInput`. Mirrors `validateEventDraftData`. */
export type EventInputValidation =
  | { ok: true; data: EventInput; findings: [] }
  | { ok: false; findings: Array<{ field: string; message: string }>; data?: undefined };

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function pathToString(path: readonly (string | number)[]): string {
  let out = "";
  for (const seg of path) {
    if (typeof seg === "number") {
      out += `[${seg}]`;
    } else {
      out = out ? `${out}.${seg}` : seg;
    }
  }
  return out;
}

const ROOT_INPUT_FIELDS = Object.keys(EventInputObjectSchema.shape).join(", ");

function detectLegacyDescriptionShape(value: Record<string, unknown>): string | null {
  if (typeof value.description === "string") {
    return "description";
  }
  if (Array.isArray(value.description_paragraphs)) {
    return "description_paragraphs";
  }
  return null;
}

/**
 * Validate a parsed event input. Returns `findings[]` with `{field, message}`
 * tuples on failure, mirroring the wire-shape validator's contract so
 * the CLI's `schema_invalid` envelope path can render either uniformly.
 *
 * Detects the legacy flat shape (`description: string` or
 * `description_paragraphs: string[]`) and surfaces a friendly migration
 * hint instead of letting `.strict()` emit "unknown field" — agents
 * carrying over `event.json` from v0.12.0 see the right action.
 */
export function validateEventInput(value: unknown): EventInputValidation {
  if (!isPlainObject(value)) {
    return { ok: false, findings: [{ field: "(root)", message: "Expected a JSON object" }] };
  }

  const legacyField = detectLegacyDescriptionShape(value);
  if (legacyField) {
    return {
      ok: false,
      findings: [
        {
          field: legacyField,
          message:
            "v0.13.0 replaced the flat `description` + `description_paragraphs[]` input shape with a nested `description: {intro, lineup_focus, experience_focus}` block. " +
            "Move the existing hook into `description.intro` (1–2 sentences), the first body paragraph into `description.lineup_focus` (≤4 sentences), and the second into `description.experience_focus` (≤4 sentences). " +
            "Run `localpulse drafts guide --section description` for the slot designations.",
        },
      ],
    };
  }

  const parsed = EventInputObjectSchema.safeParse(value);
  if (parsed.success) {
    return { ok: true, data: parsed.data, findings: [] };
  }

  const findings: Array<{ field: string; message: string }> = [];
  for (const issue of parsed.error.issues) {
    if (issue.code === z.ZodIssueCode.unrecognized_keys) {
      for (const key of issue.keys) {
        const parent = pathToString(issue.path);
        const field = parent ? `${parent}.${key}` : key;
        findings.push({
          field,
          message:
            issue.path.length === 0
              ? `Unknown field '${key}'. Accepted fields: ${ROOT_INPUT_FIELDS}`
              : `unknown field '${key}'`,
        });
      }
      continue;
    }
    findings.push({ field: pathToString(issue.path) || "(root)", message: issue.message });
  }
  findings.sort((a, b) =>
    a.field === b.field ? a.message.localeCompare(b.message) : a.field.localeCompare(b.field),
  );
  return { ok: false, findings };
}

/**
 * Read an event JSON file (or stdin when path === "-") and return the
 * raw parsed value. Mirrors `readEventDraftDataFile` so the CLI can
 * report parse errors and schema errors independently.
 */
export async function readEventInputFile(path: string): Promise<unknown> {
  if (path === "-") {
    const { stdin } = await import("node:process");
    let buffer = "";
    for await (const chunk of stdin as AsyncIterable<Buffer>) {
      buffer += chunk.toString("utf-8");
    }
    return JSON.parse(buffer);
  }
  const { readFile } = await import("node:fs/promises");
  const contents = await readFile(path, "utf-8");
  return JSON.parse(contents);
}
