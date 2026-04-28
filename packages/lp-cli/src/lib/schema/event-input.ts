/**
 * CLI input validator. Layers the CLI-only sentence-count windows
 * (`intro`: 1–2 sentences, body slots: ≤4 sentences) on top of the
 * structural `EventInputObjectSchema` shared from `@localpulse/api-contracts`.
 * The shared schema is what both the CLI and the served
 * `/.well-known/localpulse/event-schema.json` derive from — sentence
 * counts can't be expressed in JSON Schema (Intl.Segmenter is
 * runtime-only), so they're enforced here as post-parse findings.
 *
 * The wire payload (`EventDraftData`) is flattened by `mapInputToWire`
 * before the request is sent. The cross-field refinements
 * (cancel/sold-out/postpone exclusivity) live on the wire schema and
 * re-run after mapping in `_shared.ts` and `drafts lint`.
 */

import { z } from "zod";

import {
  EventInputObjectSchema,
  type EventInput,
} from "@localpulse/api-contracts";

import {
  BODY_MAX_SENTENCES,
  BODY_MIN_SENTENCES,
  INTRO_MAX_SENTENCES,
  INTRO_MIN_SENTENCES,
} from "../audit/event-draft-audit";
import { sentenceCount } from "./sentences";

export { EventInputObjectSchema };
export type { EventInput };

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

interface SlotSentenceWindow {
  readonly slot: "intro" | "lineup_focus" | "experience_focus";
  readonly min: number;
  readonly max: number;
  readonly hint: string;
}

const SLOT_SENTENCE_WINDOWS: readonly SlotSentenceWindow[] = [
  {
    slot: "intro",
    min: INTRO_MIN_SENTENCES,
    max: INTRO_MAX_SENTENCES,
    hint: "the hook — name the headliner, the venue space, and one concrete fact",
  },
  {
    slot: "lineup_focus",
    min: BODY_MIN_SENTENCES,
    max: BODY_MAX_SENTENCES,
    hint: "who is playing and why this pairing matters tonight",
  },
  {
    slot: "experience_focus",
    min: BODY_MIN_SENTENCES,
    max: BODY_MAX_SENTENCES,
    hint: "what the night feels like — room character, audience format, time arc",
  },
];

function checkDescriptionSentenceWindows(
  description: EventInput["description"],
): Array<{ field: string; message: string }> {
  const findings: Array<{ field: string; message: string }> = [];
  for (const { slot, min, max, hint } of SLOT_SENTENCE_WINDOWS) {
    const text = description[slot];
    // No early-skip on whitespace-only input. `sentenceCount` returns 0
    // on blank input, which lands below `min` (1) and produces the
    // finding — same semantics as the old Zod `.refine(inSentenceRange)`
    // it replaces.
    const n = sentenceCount(text);
    if (n < min || n > max) {
      findings.push({
        field: `description.${slot}`,
        message: `${slot} must be ${min}–${max} sentences (${hint}). See the \`description\` section of the editorial charter on the \`/dev\` devdocs page.`,
      });
    }
  }
  return findings;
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
            "Run `localpulse drafts schema --field description` for the field shape.",
        },
      ],
    };
  }

  const parsed = EventInputObjectSchema.safeParse(value);
  if (!parsed.success) {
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

  const sentenceFindings = checkDescriptionSentenceWindows(parsed.data.description);
  if (sentenceFindings.length > 0) {
    return { ok: false, findings: sentenceFindings };
  }

  return { ok: true, data: parsed.data, findings: [] };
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
