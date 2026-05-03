import { describe, expect, it, test } from "bun:test";

import { CliApiError } from "../../lib/wire";
import { classifyError } from "../../lib/emit";
import { buildDraftsPublishMinimalEnvelope } from "./publish";

describe("buildDraftsPublishMinimalEnvelope", () => {
  // Regression: when client-side schema validation rejects the stored
  // event_data (legacy rows pre-dating a schema reshape), we still want
  // to emit a `published` envelope on a successful POST so agents see
  // success on the same `code` they branch on for `events publish`.
  test("emits status=success + code=published with the canonical discriminants", () => {
    const envelope = buildDraftsPublishMinimalEnvelope({
      publishResult: {
        status: "ok",
        poster_id: "p1",
        event_url: "/events/amsterdam/e/foo--p1/",
        is_duplicate: false,
      },
      draftId: "d1",
    });
    expect(envelope.status).toBe("success");
    expect(envelope.code).toBe("published");
    expect(envelope.draft_id).toBe("d1");
    expect(envelope.poster_id).toBe("p1");
    expect(envelope.event_url).toBe("/events/amsterdam/e/foo--p1/");
    expect(envelope.publish_status).toBe("ok");
    expect(envelope.published_new).toBe(true);
  });

  // Regression: the canonical duplicate-state field is `published_new`
  // (mirrors `events publish`); the backend's `is_duplicate` boolean
  // must NOT leak through. Two redundant duplicate-state fields invite
  // agents to branch on the wrong one.
  test("inverts is_duplicate=true into published_new=false and strips is_duplicate", () => {
    const envelope = buildDraftsPublishMinimalEnvelope({
      publishResult: {
        status: "ok",
        poster_id: "p1",
        event_url: "/x/",
        is_duplicate: true,
      },
      draftId: "d1",
    });
    expect(envelope.published_new).toBe(false);
    expect(envelope).not.toHaveProperty("is_duplicate");
  });

  test("carries empty check_warnings and advisories arrays (parity with events publish envelope)", () => {
    const envelope = buildDraftsPublishMinimalEnvelope({
      publishResult: {
        status: "ok",
        poster_id: "p1",
        event_url: "/x/",
        is_duplicate: false,
      },
      draftId: "d1",
    });
    expect(envelope.check_warnings).toEqual([]);
    expect(envelope.advisories).toEqual([]);
  });
});

describe("drafts publish failure-code mapping (via the shared classifier)", () => {
  // Regression: the `drafts publish <id>` flow must reuse the existing
  // taxonomy — no new failure codes. These tests pin the backend-code →
  // CLI-code mapping the command relies on.

  it("maps backend `duplicate_event` (409) to `duplicate_already_published` + EXIT 5", () => {
    const envelope = classifyError(
      new CliApiError("Duplicate event", {
        httpStatus: 409,
        body: {
          detail: {
            code: "duplicate_event",
            message: "matches /events/x/",
            details: { poster_id: "p1", event_url: "/events/x/" },
          },
        },
      }),
    ) as Record<string, unknown>;
    expect(envelope.code).toBe("duplicate_already_published");
    expect(envelope.exit_code).toBe(5);
    expect(envelope.published_new).toBe(false);
    expect(envelope.existing_resource_id).toBe("p1");
    expect(envelope.existing_event_url).toBe("/events/x/");
  });

  it("maps backend `invalid_event_data` (422) to `schema_invalid`", () => {
    const envelope = classifyError(
      new CliApiError("Invalid event_data", {
        httpStatus: 422,
        body: {
          detail: {
            code: "invalid_event_data",
            message: "validation failed",
            details: { errors: [{ loc: ["body", "title"], msg: "required" }] },
          },
        },
      }),
    ) as Record<string, unknown>;
    expect(envelope.code).toBe("schema_invalid");
    expect((envelope.next_action as Record<string, unknown>).action).toBe(
      "fix_input",
    );
  });

  // Regression: an earlier draft of `runDraftsPublish` collapsed every
  // 404 from the publish call into `draft_not_found`, masking the
  // backend's distinct `draft_media_not_found` code (which carries a
  // different `next_action` for the missing-media recovery path).
  // Publish-step 404s must flow through `classifyError` so the backend
  // code reaches the agent intact.
  it("maps publish-step 404 with backend `draft_media_not_found` to `not_found` (NOT draft_not_found)", () => {
    const envelope = classifyError(
      new CliApiError("Draft media not found", {
        httpStatus: 404,
        body: {
          detail: {
            code: "draft_media_not_found",
            message: "Media for draft d1 not found",
            details: { draft_id: "d1", media_id: "m1" },
          },
        },
      }),
    ) as Record<string, unknown>;
    expect(envelope.code).toBe("not_found");
    expect(envelope.code).not.toBe("draft_not_found");
    const nextAction = envelope.next_action as Record<string, unknown>;
    expect(nextAction.action).toBe("ask_human");
    expect(nextAction.reason).toBe("media_id_unknown");
    expect(nextAction.media_id).toBe("m1");
  });

  it("maps backend `missing_draft_media` (422) to `schema_invalid` with target_field=media", () => {
    const envelope = classifyError(
      new CliApiError("Missing draft media", {
        httpStatus: 422,
        body: {
          detail: {
            code: "missing_draft_media",
            message: "draft has no primary media",
            details: { draft_id: "d1" },
          },
        },
      }),
    ) as Record<string, unknown>;
    expect(envelope.code).toBe("schema_invalid");
    const nextAction = envelope.next_action as Record<string, unknown>;
    expect(nextAction.action).toBe("fix_input");
    // `target_field: "media"` is the publish-specific signal that lets agents
    // distinguish a missing-media 422 from an event_data 422 — covered nowhere else.
    expect(nextAction.target_field).toBe("media");
  });
});
