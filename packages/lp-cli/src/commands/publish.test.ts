import { describe, expect, test } from "bun:test";

import { CliApiError } from "../lib/wire";
import { classifyError } from "../lib/emit";
import { buildPublishSuccessEnvelope } from "./publish";

/**
 * The duplicate-event envelope used to be built by an inline
 * `buildDuplicateEnvelope` helper in `commands/publish.ts`. After the
 * WP-07 follow-up the same envelope is produced by the shared classifier
 * via `lib/emit/remedies.ts#duplicate_event` — drive these tests through
 * the public surface so they exercise the production code path.
 */
function classifyDuplicate(details: Record<string, unknown>): {
  envelope: Record<string, unknown>;
} {
  const error = new CliApiError("Duplicate event", {
    httpStatus: 409,
    body: {
      detail: {
        code: "duplicate_event",
        message: "This event matches existing event /events/x.",
        details,
      },
    },
  });
  return { envelope: classifyError(error) as Record<string, unknown> };
}

describe("classifyError → duplicate_event remedy", () => {
  test("promotes only poster_id + event_url from the backend body", () => {
    const { envelope } = classifyDuplicate({
      poster_id: "p1",
      event_url: "/events/amsterdam/e/foo--p1/",
      similarity: 0.95,
      internal_note: "some server-side hint",
    });
    expect(envelope.code).toBe("duplicate_already_published");
    expect(envelope.exit_code).toBe(5);
    expect(envelope.existing_resource_id).toBe("p1");
    expect(envelope.existing_event_url).toBe("/events/amsterdam/e/foo--p1/");
    // Arbitrary backend keys (`similarity`, `internal_note`) ride inside
    // `detail.details` on the wire but never leak to envelope-level
    // fields.
    expect(envelope).not.toHaveProperty("similarity");
    expect(envelope).not.toHaveProperty("internal_note");
    // The old field name is gone — agents read `existing_event_url`.
    expect(envelope).not.toHaveProperty("event_url");
    expect(envelope).not.toHaveProperty("poster_id");
  });

  test("three independent failure signals all say 'not a publish' (regression for 2026-04-24 Haiku misread)", () => {
    const { envelope } = classifyDuplicate({
      poster_id: "p1",
      event_url: "/events/amsterdam/e/foo--p1/",
    });
    expect(envelope.status).toBe("failure");
    expect(envelope.code).toBe("duplicate_already_published");
    expect(envelope.next_action).toMatchObject({
      action: "skip",
      reason: "duplicate",
      existing_resource_id: "p1",
      existing_url: "/events/amsterdam/e/foo--p1/",
    });
    expect(envelope.published_new).toBe(false);
  });

  test("sets existing_event_url to null when the backend doesn't return one", () => {
    const { envelope } = classifyDuplicate({ poster_id: "p1" });
    expect(envelope.existing_event_url).toBeNull();
    expect(envelope.next_action).toMatchObject({
      action: "skip",
      reason: "duplicate",
      existing_resource_id: "p1",
      existing_url: null,
    });
  });

  test("falls back to `unknown` when poster_id is missing", () => {
    const { envelope } = classifyDuplicate({});
    expect(envelope.existing_resource_id).toBe("unknown");
  });

  test("ignores non-string poster_id / event_url values", () => {
    const { envelope } = classifyDuplicate({
      poster_id: 42 as unknown as string,
      event_url: { href: "x" } as unknown as string,
    });
    expect(envelope.existing_resource_id).toBe("unknown");
    expect(envelope.existing_event_url).toBeNull();
  });

  test("always sets status=failure, published_new=false, skip next_action", () => {
    const { envelope } = classifyDuplicate({
      poster_id: "p1",
      event_url: "/x/",
    });
    expect(envelope.status).toBe("failure");
    expect(envelope.published_new).toBe(false);
    expect(envelope.code).toBe("duplicate_already_published");
    expect((envelope.next_action as Record<string, unknown>).action).toBe(
      "skip",
    );
  });
});

describe("buildPublishSuccessEnvelope", () => {
  const summary = { fields: [], findings: [] } as unknown as Parameters<
    typeof buildPublishSuccessEnvelope
  >[0]["summary"];

  // Regression (Bugbot, low severity): the success envelope used to
  // spread `publishResult` wholesale, so the backend `is_duplicate`
  // boolean rode along next to `published_new`. Two redundant
  // duplicate-state fields invite agents to branch on the wrong one,
  // so the envelope must surface only the canonical `published_new`.
  test("strips backend is_duplicate from the success envelope spread", () => {
    const envelope = buildPublishSuccessEnvelope({
      publishResult: {
        status: "ok",
        poster_id: "p1",
        event_url: "/events/x/",
        is_duplicate: true,
      },
      draftId: "d1",
      summary,
      checkWarnings: [],
    });
    expect(envelope).not.toHaveProperty("is_duplicate");
    expect(envelope.published_new).toBe(false);
    // `publishResult.status` collides with the envelope-level `status`
    // discriminant; it must surface as `publish_status` instead.
    expect(envelope.status).toBe("success");
    expect(envelope.publish_status).toBe("ok");
  });

  test("propagates published_new=true when not a duplicate", () => {
    const envelope = buildPublishSuccessEnvelope({
      publishResult: {
        status: "ok",
        poster_id: "p1",
        event_url: "/events/x/",
        is_duplicate: false,
      },
      draftId: "d1",
      summary,
      checkWarnings: [],
    });
    expect(envelope).not.toHaveProperty("is_duplicate");
    expect(envelope.published_new).toBe(true);
  });
});
