import { DRAFT_STATUSES, type DraftStatus } from "../../lib/wire";

export const VALID_DRAFT_STATUSES: ReadonlySet<string> = new Set<DraftStatus>(DRAFT_STATUSES);
