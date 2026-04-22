/**
 * CLI-ergonomics validator for `EventDraftData`.
 *
 * Thin wrapper over `EventDraftDataSchema.safeParse` — Zod enforces the
 * rules; this module formats Zod issues into `{field, message}` findings
 * that the CLI prints line-by-line and the webapp draft dashboard
 * displays.
 *
 * Per `AGENTS.md`: structural checks only, no semantic/vocabulary hints
 * ("did you mean" suggestions are a bug since entity vocabulary is
 * free-form).
 *
 * Pre-WP-07 this was ~330 lines of rules that duplicated the Zod schema;
 * WP-07 collapsed it into this walker. `EventDraftDataSchema` is the
 * single source of truth.
 */
import type { ZodIssue } from "zod";
import { z } from "zod";

import type { EventDraftData } from "./event-draft-data";
import { EntityDraftSchema, EventDraftDataSchema } from "./event-draft-data";

const ROOT_FIELDS_STR = Object.keys(EventDraftDataSchema.shape).join(", ");
const ENTITY_FIELDS_STR = Object.keys(EntityDraftSchema.shape).join(", ");
// `EntityLinkSchema` wraps its object with `.superRefine` so its shape is
// not directly exposed via `.shape`. The link contract is fixed to these
// two fields by design, so hardcoding here is safe.
const ENTITY_LINK_FIELDS_STR = "type, url";

export type ValidationFinding = { field: string; message: string };

export type ValidationResult =
  | { ok: true; data: EventDraftData; findings: [] }
  | { ok: false; findings: ValidationFinding[]; data?: undefined };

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

function formatUnrecognizedKey(parent: string, key: string): ValidationFinding {
  if (parent === "") {
    return {
      field: key,
      message: `Unknown field '${key}'. Accepted fields: ${ROOT_FIELDS_STR}`,
    };
  }
  const fullPath = `${parent}.${key}`;
  if (/^entities\[\d+\]$/.test(parent)) {
    return {
      field: fullPath,
      message: `unknown entity field '${key}'. Accepted fields: ${ENTITY_FIELDS_STR}`,
    };
  }
  if (/^entities\[\d+\]\.links\[\d+\]$/.test(parent)) {
    return {
      field: fullPath,
      message: `unknown entity link field '${key}' (accepted: ${ENTITY_LINK_FIELDS_STR})`,
    };
  }
  return { field: fullPath, message: `unknown field '${key}'` };
}

function formatIssues(issues: readonly ZodIssue[]): ValidationFinding[] {
  const out: ValidationFinding[] = [];
  for (const issue of issues) {
    if (issue.code === z.ZodIssueCode.unrecognized_keys) {
      const parent = pathToString(issue.path);
      for (const key of issue.keys) {
        out.push(formatUnrecognizedKey(parent, key));
      }
      continue;
    }
    const field = pathToString(issue.path) || "(root)";
    out.push({ field, message: issue.message });
  }
  return out;
}

export function validateEventDraftData(value: unknown): ValidationResult {
  if (!isPlainObject(value)) {
    return { ok: false, findings: [{ field: "(root)", message: "Expected a JSON object" }] };
  }

  const parsed = EventDraftDataSchema.safeParse(value);
  const findings: ValidationFinding[] = parsed.success ? [] : formatIssues(parsed.error.issues);

  // Zod's `.default([])` substitutes an empty array for missing
  // `event_datetime_ranges`, so Zod alone cannot surface "at least one
  // range required" as a finding. The CLI lint surface wants that
  // reported; the publish-time audit enforces the same rule separately.
  const ranges = (value as Record<string, unknown>).event_datetime_ranges;
  const rangesEmpty = !Array.isArray(ranges) || ranges.length === 0;
  const alreadyFlagged = findings.some(
    (f) => f.field === "event_datetime_ranges" || f.field.startsWith("event_datetime_ranges["),
  );
  if (rangesEmpty && !alreadyFlagged) {
    findings.push({
      field: "event_datetime_ranges",
      message: "event_datetime_ranges must contain at least one (start, stop?) entry",
    });
  }

  if (findings.length > 0) {
    findings.sort((a, b) =>
      a.field === b.field ? a.message.localeCompare(b.message) : a.field.localeCompare(b.field),
    );
    return { ok: false, findings };
  }
  return { ok: true, data: parsed.data as EventDraftData, findings: [] };
}

/**
 * Read an event JSON file (or stdin when path === "-") and return the
 * parsed value. Separated from validation so the CLI can report parse
 * errors and schema errors independently.
 */
export async function readEventDraftDataFile(path: string): Promise<unknown> {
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
