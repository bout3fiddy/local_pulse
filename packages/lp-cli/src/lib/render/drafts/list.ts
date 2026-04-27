import { draftEditUrl } from "../../wire";
import type { DraftListItem, DraftStatus } from "../../wire";
import { formatVenueLocalDateTime } from "../datetime";
import { safeText } from "../format-value";
import type { Styles } from "../styles";

export type DraftStatusCounts = Record<DraftStatus, number>;

const STATUS_COL_WIDTH = 10;

function styleStatus(status: DraftStatus, styles: Styles): string {
  switch (status) {
    case "ready":
      return styles.ok(status.padEnd(STATUS_COL_WIDTH));
    case "failed":
      return styles.err(status.padEnd(STATUS_COL_WIDTH));
    case "uploading":
    case "processing":
      return styles.warn(status.padEnd(STATUS_COL_WIDTH));
  }
}

export function formatDraftsList(
  drafts: DraftListItem[],
  counts: DraftStatusCounts,
  baseUrl: string,
  styles: Styles,
): string {
  if (drafts.length === 0) return "No drafts.\n";

  const lines: string[] = [];
  const summary = (Object.entries(counts) as Array<[DraftStatus, number]>)
    .filter(([, n]) => n > 0)
    .map(([s, n]) => `${n} ${s}`)
    .join(", ");
  lines.push(styles.hint(`Drafts: ${drafts.length} total (${summary})`));
  lines.push("");

  for (const draft of drafts) {
    const id = styles.dim(safeText(draft.id));
    const status = styleStatus(draft.status, styles);
    const when = styles.date(formatVenueLocalDateTime(draft.updated_at));
    const title = draft.metadata?.event_title
      ? `  ${styles.title(`"${safeText(draft.metadata.event_title)}"`)}`
      : "";
    lines.push(`${id}  ${status}  ${when}${title}`);
    if (draft.status === "failed" && draft.error_message) {
      lines.push(`  ${styles.err("Error:")} ${safeText(draft.error_message)}`);
    }
    lines.push(`  ${styles.url(draftEditUrl(baseUrl, draft.id))}`);
  }
  lines.push("");
  return lines.join("\n");
}
