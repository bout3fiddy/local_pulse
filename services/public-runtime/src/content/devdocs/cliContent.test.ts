/**
 * Devdocs sample-event audit drift regression.
 *
 * The `/dev` install/usage tutorial embeds `SAMPLE_MINIMAL_EVENT_JSON`
 * verbatim. If an agent copies it into `event.json` and runs `localpulse
 * drafts lint`, they expect zero findings — that is the whole point of a
 * "minimal" sample. Pin both gates here:
 *
 *   1. The sample parses against `EventDraftDataSchema` (structural).
 *   2. The sample produces zero audit findings (editorial).
 *
 * Either gate failing = the on-page sample teaches agents to write JSON
 * that the live `drafts lint` command will reject.
 */

import { describe, expect, test } from "vitest";

import {
  EventDraftDataSchema,
  type EventDraftData,
} from "@localpulse/api-contracts";
import { auditEventDraftData } from "../../../../../packages/lp-cli/src/lib/audit";

import { SAMPLE_MINIMAL_EVENT_JSON } from "./cliContent";

describe("SAMPLE_MINIMAL_EVENT_JSON ↔ event-draft audit drift", () => {
  test("the on-page sample is valid JSON", () => {
    expect(() => JSON.parse(SAMPLE_MINIMAL_EVENT_JSON)).not.toThrow();
  });

  test("the on-page sample parses against EventDraftDataSchema", () => {
    const body = JSON.parse(SAMPLE_MINIMAL_EVENT_JSON);
    const parsed = EventDraftDataSchema.safeParse(body);
    if (!parsed.success) {
      throw new Error(
        `SAMPLE_MINIMAL_EVENT_JSON failed schema parse: ${JSON.stringify(parsed.error.issues, null, 2)}`,
      );
    }
  });

  test("the on-page sample passes the editorial audit with zero findings", () => {
    // Parse through the schema first so Zod defaults (e.g. `embed_urls: []`)
    // are applied — this matches what `localpulse drafts lint` does in
    // `validateEventDraftData` before invoking the audit.
    const raw = JSON.parse(SAMPLE_MINIMAL_EVENT_JSON);
    const parsed = EventDraftDataSchema.safeParse(raw);
    if (!parsed.success) {
      throw new Error(
        `SAMPLE_MINIMAL_EVENT_JSON failed schema parse: ${JSON.stringify(parsed.error.issues, null, 2)}`,
      );
    }
    const result = auditEventDraftData(parsed.data as EventDraftData);
    if (result.findings.length > 0) {
      const summary = result.findings
        .map((f) => `${f.field}: ${f.message}`)
        .join("\n  ");
      throw new Error(
        `SAMPLE_MINIMAL_EVENT_JSON produced audit findings:\n  ${summary}`,
      );
    }
    expect(result.pass).toBe(true);
  });
});
