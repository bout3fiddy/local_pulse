import { safeText } from "../format-value";
import type { Styles } from "../styles";

export function formatPublishResult(args: {
  posterId: string;
  fullEventUrl: string;
  isDuplicate: boolean;
  styles: Styles;
}): string {
  const { posterId, fullEventUrl, isDuplicate, styles } = args;
  const lines: string[] = [];
  lines.push(`${styles.ok("Published:")} ${styles.dim(safeText(posterId))}`);
  lines.push(`${styles.title("Event:")} ${styles.url(safeText(fullEventUrl))}`);
  if (isDuplicate) {
    lines.push(
      styles.dim("(Duplicate of an existing event — server returned the canonical URL.)"),
    );
  }
  return `${lines.join("\n")}\n`;
}
