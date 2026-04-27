import { formatVenueLocalDateTime } from "../datetime";
import { pluralize, safeText } from "../format-value";
import type { Styles } from "../styles";

export type BatchDeleteTarget = {
  id: string;
  status: string;
  title: string | null;
  updated_at: string;
};

export function formatDraftDeleted(draftId: string, styles: Styles): string {
  return `${styles.ok("Deleted")} draft ${styles.dim(safeText(draftId))}.\n`;
}

export function formatDraftAlreadyAbsent(draftId: string, styles: Styles): string {
  return `Draft ${styles.dim(safeText(draftId))} ${styles.warn("already absent")} (no-op).\n`;
}

export function formatDraftSingleDryRun(draftId: string, styles: Styles): string {
  return `${styles.hint("Dry run — would delete draft")} ${styles.dim(safeText(draftId))}.\n`;
}

function selectorSuffix(status: string, olderThan: string | undefined): string {
  return `status=${status}${olderThan ? `, older-than=${olderThan}` : ""}`;
}

export function formatDraftsBatchDryRun(
  status: string,
  olderThan: string | undefined,
  targets: BatchDeleteTarget[],
  styles: Styles,
): string {
  const lines: string[] = [];
  lines.push(
    styles.hint(
      `Dry run — would delete ${pluralize(targets.length, "draft")} matching ${selectorSuffix(status, olderThan)}.`,
    ),
  );
  for (const t of targets) {
    const titlePart = t.title ? `  ${styles.title(`"${safeText(t.title)}"`)}` : "";
    lines.push(
      `  ${styles.dim(safeText(t.id))}  ${styles.date(formatVenueLocalDateTime(t.updated_at))}${titlePart}`,
    );
  }
  return `${lines.join("\n")}\n`;
}

export function formatDraftsBatchDeleted(
  status: string,
  olderThan: string | undefined,
  deletedCount: number,
  skippedCount: number,
  styles: Styles,
): string {
  const lines: string[] = [];
  lines.push(
    `${styles.ok("Deleted")} ${pluralize(deletedCount, "draft")} matching ${selectorSuffix(status, olderThan)}.`,
  );
  if (skippedCount > 0) {
    lines.push(styles.dim(`Skipped ${skippedCount} (already absent).`));
  }
  return `${lines.join("\n")}\n`;
}
