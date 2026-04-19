/**
 * CLI `drafts list` — re-exports the draft row schema with a compact
 * response envelope used by `/api/cli/drafts`.
 */
import { z } from "zod";

import { DraftRowSchema, DraftStatusSchema, DRAFT_STATUSES } from "../drafts/draft";

export { DraftRowSchema, DraftStatusSchema, DRAFT_STATUSES };

export const CliDraftListSchema = z.object({
  drafts: z.array(DraftRowSchema),
});

export type CliDraftList = z.infer<typeof CliDraftListSchema>;
