import { describe, expect, it } from "bun:test";

import { CliApiError } from "../../lib/wire";
import { classifyError } from "../../lib/emit";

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
