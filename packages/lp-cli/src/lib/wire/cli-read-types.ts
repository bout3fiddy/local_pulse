/**
 * Re-exports of CLI read-surface types from `@localpulse/api-contracts`.
 * Source of truth lives in the contracts package — this file keeps the
 * `./cli-read-types` import path stable for call sites across the CLI.
 */

import type {
  CliInfo,
  CliSearchCard,
  CliSearchResponse,
  DraftRow,
  DraftStatus,
  EditableEntity,
  EditableEventFields,
  EditableMediaItem,
  EditableResult,
} from "@localpulse/api-contracts";
import { DRAFT_STATUSES } from "@localpulse/api-contracts";

export type CliInfoResult = CliInfo;
export type SearchEventCard = CliSearchCard;
export type SearchEventsResult = CliSearchResponse;
export type DraftListItem = DraftRow;
export type {
  DraftStatus,
  EditableEntity,
  EditableEventFields,
  EditableMediaItem,
  EditableResult,
};
export { DRAFT_STATUSES };
