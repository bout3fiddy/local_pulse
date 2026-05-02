import { describe, expect, it } from "bun:test";

import type { EventDraftData } from "@localpulse/api-contracts";

import type { AuditFinding, PosterAuditFinding } from "../lib/audit";

import type { CreateAndUploadResult } from "./_shared";
import { CliApiError } from "../lib/wire";
import {
  buildDraftsCreateSuccessEnvelope,
  buildEditAuditSummary,
  classifyDeleteError,
  filterKnownEventDataKeys,
  splitDraftSetFields,
} from "./drafts";

describe("splitDraftSetFields", () => {
  it("routes top-level draft fields", () => {
    const { topLevel, eventData } = splitDraftSetFields({
      status: "failed",
      error_message: "boom",
    });
    expect(topLevel).toEqual({ status: "failed", error_message: "boom" });
    expect(eventData).toEqual({});
  });

  it("routes event_data fields by allowlist", () => {
    const { topLevel, eventData } = splitDraftSetFields({
      title: "Hello",
      is_sold_out: true,
    });
    expect(topLevel).toEqual({});
    expect(eventData).toEqual({ title: "Hello", is_sold_out: true });
  });

  it("handles mixed top-level and event_data", () => {
    const { topLevel, eventData } = splitDraftSetFields({
      status: "ready",
      title: "Hello",
    });
    expect(topLevel).toEqual({ status: "ready" });
    expect(eventData).toEqual({ title: "Hello" });
  });

  it("rejects unknown keys with a helpful message", () => {
    expect(() => splitDraftSetFields({ bogus_field: 1 })).toThrow(
      /Unknown --set field: `bogus_field`/,
    );
  });

  it("routes entities into event_data (JSON pass-through; backend normalizes)", () => {
    const { topLevel, eventData } = splitDraftSetFields({
      entities: [
        {
          name: "Iguana Death Cult",
          entity_type: "performer",
          links: [
            { type: "spotify", url: "https://open.spotify.com/artist/x" },
          ],
        },
      ],
    });
    expect(topLevel).toEqual({});
    expect(eventData).toEqual({
      entities: [
        {
          name: "Iguana Death Cult",
          entity_type: "performer",
          links: [
            { type: "spotify", url: "https://open.spotify.com/artist/x" },
          ],
        },
      ],
    });
  });
});

describe("buildEditAuditSummary", () => {
  // Regression: `drafts edit --json` with a null merged event_data (a
  // top-level-only edit whose merged doc failed schema validation) emits
  // `audit: { pass: false, findings: [] }` — not `pass: true` — so
  // automation keyed off `audit.pass` never reads a null merge as a
  // clean audit.
  it("reports pass:false when no event_data was audited (top-level-only edit)", () => {
    expect(buildEditAuditSummary({ mergedEventData: null, findings: [] })).toEqual({
      pass: false,
      findings: [],
      advisories: [],
    });
  });

  it("reports pass:false when the merged event_data failed schema validation", () => {
    const findings: AuditFinding[] = [
      { field: "title", message: "too short", action: "tighten" },
    ];
    expect(buildEditAuditSummary({ mergedEventData: null, findings })).toEqual({
      pass: false,
      findings: [],
      advisories: [],
    });
  });

  it("reports pass:false with the audit findings when event_data was audited", () => {
    const merged = { title: "OK" } as unknown as EventDraftData;
    const findings: AuditFinding[] = [
      { field: "description", message: "missing", action: "add one" },
    ];
    expect(buildEditAuditSummary({ mergedEventData: merged, findings })).toEqual({
      pass: false,
      findings,
      advisories: [],
    });
  });

  it("reports pass:true with empty findings when event_data audited clean", () => {
    const merged = { title: "OK" } as unknown as EventDraftData;
    expect(buildEditAuditSummary({ mergedEventData: merged, findings: [] })).toEqual({
      pass: true,
      findings: [],
      advisories: [],
    });
  });

  it("threads advisories through the summary when event_data was audited", () => {
    const merged = { title: "OK" } as unknown as EventDraftData;
    const advisories: AuditFinding[] = [
      { field: "entities", message: "no links", action: "consider adding" },
    ];
    expect(
      buildEditAuditSummary({ mergedEventData: merged, findings: [], advisories }),
    ).toEqual({
      pass: true,
      findings: [],
      advisories,
    });
  });
});

describe("buildDraftsCreateSuccessEnvelope", () => {
  function makeResult(overrides: Partial<CreateAndUploadResult>): CreateAndUploadResult {
    return {
      draftId: "drafts/u@x.com/abc",
      eventData: { title: "T", venue_name: "V" } as unknown as EventDraftData,
      apiUrl: "http://localhost:8000",
      token: "tok",
      findings: [],
      checkWarnings: [],
      collided: false,
      posterFindings: [],
      ...overrides,
    };
  }

  // Regression: `publishable` must gate on both `auditSummary.pass` and
  // poster findings. `events publish` blocks on poster findings even
  // when `drafts create` only warns, so a draft with a too-small poster
  // and a clean editorial audit must report `publishable: false` —
  // the dry-run envelope and the success envelope have to agree.
  it("publishable is false when poster findings exist even with clean editorial audit", () => {
    const posterFindings: PosterAuditFinding[] = [
      {
        vector: "file_size_floor",
        file: "p.jpg",
        message: "too small",
        action: "Use a poster ≥ 80kB",
        observed: 12000,
        threshold: 80000,
      } as unknown as PosterAuditFinding,
    ];
    const env = buildDraftsCreateSuccessEnvelope({
      result: makeResult({ posterFindings }),
      code: "draft_created",
      createdNew: true,
      baseUrl: "http://localhost:5173",
      summary: { fields: [], findings: [] } as unknown as ReturnType<
        typeof import("../lib/audit").buildSummaryCard
      >,
    });
    expect(env.publishable).toBe(false);
    expect(env.poster_findings).toBe(posterFindings);
  });

  it("publishable is true when both editorial audit and poster audit are clean", () => {
    const env = buildDraftsCreateSuccessEnvelope({
      result: makeResult({}),
      code: "draft_created",
      createdNew: true,
      baseUrl: "http://localhost:5173",
      summary: { fields: [], findings: [] } as unknown as ReturnType<
        typeof import("../lib/audit").buildSummaryCard
      >,
    });
    expect(env.publishable).toBe(true);
  });

  it("publishable is false when editorial audit has findings", () => {
    const findings: AuditFinding[] = [
      { field: "title", message: "too short", action: "tighten" },
    ];
    const env = buildDraftsCreateSuccessEnvelope({
      result: makeResult({ findings }),
      code: "draft_created",
      createdNew: true,
      baseUrl: "http://localhost:5173",
      summary: { fields: [], findings: [] } as unknown as ReturnType<
        typeof import("../lib/audit").buildSummaryCard
      >,
    });
    expect(env.publishable).toBe(false);
  });
});

describe("classifyDeleteError", () => {
  // Regression: `code` and `next_action` must agree on the failure
  // surface. Agents that branch on `status -> code -> next_action`
  // (without reading `http_status`) need to distinguish 401 expired-auth
  // from 429 throttle from generic 4xx so the self-healing dispatch
  // table can reach `fix_auth` / `retry`.
  it("maps 401 to auth_token_invalid + fix_auth + EXIT.auth", () => {
    const { code, exitCode, next_action } = classifyDeleteError(
      new CliApiError("unauthorized", { httpStatus: 401 }),
    );
    // Regression: the shared taxonomy reserves `auth_required` for
    // "no token" and uses `auth_token_invalid` for "token present but
    // rejected mid-operation". 401/403 reach this classifier only after
    // `ensureAuthenticatedToken` succeeded, so the token was rejected —
    // `auth_token_invalid` is the right code, matching
    // `classifyByHttpStatus` and `runAuthStatus`.
    expect(code).toBe("auth_token_invalid");
    expect(next_action.action).toBe("fix_auth");
    // Regression: wrapping shell scripts dispatch on the exit code
    // without parsing JSON; auth failures must use the dedicated
    // `EXIT.auth` (2), not the generic 1.
    expect(exitCode).toBe(2);
    // Regression: the recovery command must match
    // `authLoginNextAction()` so an agent that keys off
    // `next_action.command` sees the same value across `auth status`,
    // `events publish`, and `drafts delete`.
    expect((next_action as { command?: string }).command).toBe(
      "auth login --device",
    );
  });

  it("maps 403 to auth_token_invalid + fix_auth + EXIT.auth", () => {
    const { code, exitCode, next_action } = classifyDeleteError(
      new CliApiError("forbidden", { httpStatus: 403 }),
    );
    expect(code).toBe("auth_token_invalid");
    expect(next_action.action).toBe("fix_auth");
    expect(exitCode).toBe(2);
    expect((next_action as { command?: string }).command).toBe(
      "auth login --device",
    );
  });

  it("maps 429 to rate_limited_429 + retry", () => {
    const { code, next_action } = classifyDeleteError(
      new CliApiError("throttled", { httpStatus: 429 }),
    );
    expect(code).toBe("rate_limited_429");
    expect(next_action.action).toBe("retry");
  });

  it("maps 5xx to server_error_5xx + retry", () => {
    const { code, next_action } = classifyDeleteError(
      new CliApiError("backend down", { httpStatus: 503 }),
    );
    expect(code).toBe("server_error_5xx");
    expect(next_action.action).toBe("retry");
  });

  it("maps other 4xx to api_error_other + ask_human(api_error)", () => {
    const { code, next_action } = classifyDeleteError(
      new CliApiError("bad request", { httpStatus: 400 }),
    );
    expect(code).toBe("api_error_other");
    expect(next_action.action).toBe("ask_human");
    // Regression: the catch-all 4xx branch must NOT default to
    // `reason: "id_unknown"`. Mapping 400 / 422 / generic 4xx to
    // "id_unknown" misleads operators into chasing a missing draft ID
    // when the real fault is a malformed request.
    expect((next_action as { reason?: string }).reason).toBe("api_error");
  });

  it("maps 422 (validation failure) to api_error_other + ask_human(api_error)", () => {
    const { code, next_action } = classifyDeleteError(
      new CliApiError("validation failed", { httpStatus: 422 }),
    );
    expect(code).toBe("api_error_other");
    expect((next_action as { reason?: string }).reason).toBe("api_error");
  });
});

describe("filterKnownEventDataKeys", () => {
  // Regression: `drafts edit` used to spread the stored `draft.event_data`
  // directly into the PATCH body. The backend serializer passes stored
  // event_data through as-is on reads, so legacy drafts can carry fields
  // that aren't in the current `.strict()` schema — merging them back
  // produced a 422 even on a simple `--set title=...` edit. The filter
  // drops unknown keys so only schema-recognised fields survive.
  it("drops keys that are not in EventDraftDataSchema", () => {
    const result = filterKnownEventDataKeys({
      title: "Real event",
      venue_name: "Real venue",
      legacy_tier_pricing: [{ tier: "GA", price_eur: 18 }],
      some_removed_field: "gone",
    });
    expect(result).toEqual({
      title: "Real event",
      venue_name: "Real venue",
    });
  });

  it("preserves every schema-known key (including nulls/empty arrays)", () => {
    const result = filterKnownEventDataKeys({
      title: "T",
      venue_name: "V",
      venue_city: null,
      event_type: null,
      tags: [],
      performers: [],
      description: null,
      description_paragraphs: [],
      event_datetime_ranges: [],
      lineup_text: null,
      pricing: null,
      ticketing_url: null,
      embed_urls: [],
      entities: [],
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
    });
    expect(Object.keys(result).sort()).toEqual(
      [
        "description",
        "description_paragraphs",
        "embed_urls",
        "entities",
        "event_datetime_ranges",
        "event_type",
        "is_cancelled",
        "is_postponed",
        "is_sold_out",
        "lineup_text",
        "performers",
        "pricing",
        "tags",
        "ticketing_url",
        "title",
        "venue_city",
        "venue_name",
      ],
    );
  });

  it("returns an empty object when input is empty", () => {
    expect(filterKnownEventDataKeys({})).toEqual({});
  });
});
