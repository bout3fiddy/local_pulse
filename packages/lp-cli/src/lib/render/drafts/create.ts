import { draftEditUrl } from "../../wire";
import { safeText } from "../format-value";
import type { Styles } from "../styles";

export function formatDraftCreated(args: {
  draftId: string;
  collided: boolean;
  baseUrl: string;
  styles: Styles;
}): string {
  const { draftId, collided, baseUrl, styles } = args;
  const safeDraftId = safeText(draftId);
  const lines: string[] = [];
  lines.push(
    collided
      ? `${styles.ok("Draft reused:")} ${styles.dim(safeDraftId)} ${styles.hint("(existing match by poster hash)")}`
      : `${styles.ok("Draft created:")} ${styles.dim(safeDraftId)}`,
  );
  lines.push(`${styles.title("Status:")} ${styles.warn("ready")} ${styles.dim("(not published)")}`);
  lines.push(`${styles.title("Edit:")}   ${styles.url(draftEditUrl(baseUrl, draftId))}`);
  return `${lines.join("\n")}\n`;
}

export function formatCreateDryRun(args: {
  eventJsonPath: string;
  title: string;
  venue: string;
  primaryMedia: string;
  extraCount: number;
  apiUrl: string;
  styles: Styles;
}): string {
  const { eventJsonPath, title, venue, primaryMedia, extraCount, apiUrl, styles } = args;
  const lines: string[] = [];
  lines.push(`${styles.ok("Dry run passed:")} ${styles.dim(safeText(eventJsonPath))}`);
  lines.push(`  ${styles.title("Title:")}  ${safeText(title)}`);
  lines.push(`  ${styles.title("Venue:")}  ${safeText(venue)}`);
  lines.push(
    `  ${styles.title("Media:")}  ${safeText(primaryMedia)}${extraCount ? styles.dim(` (+${extraCount} extra)`) : ""}`,
  );
  lines.push(`  ${styles.title("API:")}    ${styles.url(safeText(apiUrl))}`);
  return `${lines.join("\n")}\n`;
}
