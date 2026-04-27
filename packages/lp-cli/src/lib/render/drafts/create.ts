import { draftEditUrl } from "../../wire";
import type { Styles } from "../styles";

export function formatDraftCreated(args: {
  draftId: string;
  collided: boolean;
  baseUrl: string;
  styles: Styles;
}): string {
  const { draftId, collided, baseUrl, styles } = args;
  const lines: string[] = [];
  lines.push(
    collided
      ? `${styles.ok("Draft reused:")} ${styles.dim(draftId)} ${styles.hint("(existing match by poster hash)")}`
      : `${styles.ok("Draft created:")} ${styles.dim(draftId)}`,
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
  lines.push(`${styles.ok("Dry run passed:")} ${styles.dim(eventJsonPath)}`);
  lines.push(`  ${styles.title("Title:")}  ${title}`);
  lines.push(`  ${styles.title("Venue:")}  ${venue}`);
  lines.push(
    `  ${styles.title("Media:")}  ${primaryMedia}${extraCount ? styles.dim(` (+${extraCount} extra)`) : ""}`,
  );
  lines.push(`  ${styles.title("API:")}    ${styles.url(apiUrl)}`);
  return `${lines.join("\n")}\n`;
}
