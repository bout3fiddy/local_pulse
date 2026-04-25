/**
 * Domain-specific error envelope builders.
 *
 * Co-locating these here keeps the canonical message + structured shape
 * in one place: drift between routes (e.g. `crud.ts` saying "Draft not
 * found" while `media.ts` says "Draft <id> not found") is structurally
 * impossible.
 */

import { codedError, structuredError } from "./error-responses";

/**
 * 404 envelope for "draft does not exist (deleted, never minted, or
 * owned by another account)". Used at every CLI-reachable site that
 * looks up a draft by id.
 */
export function draftNotFound(
  draftId: string,
): ReturnType<typeof structuredError> {
  return structuredError(
    "draft_not_found",
    { draft_id: draftId },
    `Draft ${draftId} not found — it may be deleted or owned by a different account.`,
  );
}

/** 404 envelope for "the supplied id is not a valid UUID". */
export function draftNotFoundInvalidUuid(
  draftId: string,
): ReturnType<typeof structuredError> {
  return structuredError(
    "draft_not_found",
    { draft_id: draftId },
    `Draft "${draftId}" is not a valid UUID — that string can't refer to a draft.`,
  );
}

/**
 * 404 envelope for "draft media row not found". `mediaId` is optional
 * because the sync route can't tell which row mismatched (it gets a
 * list).
 */
export function draftMediaNotFound(
  draftId: string,
  mediaId?: string,
): ReturnType<typeof structuredError> {
  return structuredError(
    "draft_media_not_found",
    mediaId ? { draft_id: draftId, media_id: mediaId } : { draft_id: draftId },
    mediaId
      ? `Draft ${draftId} media ${mediaId} not found — already deleted, or the id was never minted on this draft.`
      : `Draft ${draftId} has no media matching that id — already deleted, or the id was never minted on this draft.`,
  );
}

/**
 * 400 / 422 message for "this string is not a valid UUID". The label
 * names the field (`Poster ID`, `run_id`, etc.).
 */
export function uuidFormatErrorMessage(label: string, value: string): string {
  return `${label} "${value}" is not a valid UUID — expected format: 8-4-4-4-12 hex chars (e.g. abc12345-...).`;
}

/** 404 envelope for "poster not found" — used by edit / cli / posters routes. */
export function posterNotFound(
  posterId: string,
): ReturnType<typeof codedError> {
  return codedError(
    `Poster ${posterId} not found — it may already be deleted, or never existed.`,
    "poster_not_found",
  );
}

/** 403 envelope for "caller doesn't own this poster". */
export function posterOwnerMismatch(
  posterId: string,
): ReturnType<typeof codedError> {
  return codedError(
    `Poster ${posterId} is owned by another account — only the original publisher (or an admin) can edit it.`,
    "poster_owner_mismatch",
  );
}

/**
 * 409 envelope for "poster is in a non-editable state". `state` names
 * the actual status (`pending_enrichment`, `failed`, etc.) so the caller
 * can wait for the right transition.
 */
export function posterNotEditableState(
  posterId: string,
  state: string | null | undefined,
): ReturnType<typeof codedError> {
  return codedError(
    `Poster ${posterId} is in state \`${state ?? "unknown"}\` — only \`compiled\`/\`enriched\` posters can be edited.`,
    "poster_not_editable_state",
  );
}
