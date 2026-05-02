import type { AuditFinding, DraftSummaryCard, PosterAuditFinding } from "../../audit";
import { formatAuditFindings } from "../../audit";
import { safeText } from "../format-value";
import type { Styles } from "../styles";
import { formatSummaryCard } from "../summary-card";

export function formatPosterFindings(findings: PosterAuditFinding[], styles: Styles): string {
  const lines: string[] = [];
  for (const f of findings) {
    lines.push(`  ${styles.err(`[${safeText(f.vector)}]`)} ${styles.dim(safeText(f.file))}: ${safeText(f.message)}`);
    lines.push(`    ${styles.sep("->")} ${safeText(f.action)}`);
  }
  return lines.length > 0 ? `${lines.join("\n")}\n` : "";
}

export function formatLintOutput(args: {
  path: string;
  card: DraftSummaryCard;
  posterFindings: PosterAuditFinding[];
  allFindings: AuditFinding[];
  advisories?: AuditFinding[];
  pass: boolean;
  styles: Styles;
}): string {
  const { path, card, posterFindings, allFindings, advisories, pass, styles } = args;
  const adv = advisories ?? [];
  const lines: string[] = [];
  lines.push(`${styles.title("Lint:")} ${styles.dim(safeText(path))}`);
  lines.push(`${styles.title("Schema:")} ${styles.ok("valid")}`);
  lines.push(formatSummaryCard(card).replace(/\n$/, ""));
  if (posterFindings.length > 0) {
    lines.push(`${styles.err("Poster content findings (lint blocking):")}`);
    lines.push(formatPosterFindings(posterFindings, styles).replace(/\n$/, ""));
  }
  if (pass) {
    if (adv.length > 0) {
      lines.push(
        `${styles.title("Audit:")} ${styles.ok("clean (liveness probes passed)")}, with ${adv.length} advisor${adv.length === 1 ? "y" : "ies"}:`,
      );
      lines.push(formatAuditFindings(adv).replace(/\n$/, ""));
    } else {
      lines.push(`${styles.title("Audit:")} ${styles.ok("clean (liveness probes passed)")}`);
    }
    return `${lines.join("\n")}\n`;
  }
  if (allFindings.length > 0) {
    lines.push(formatAuditFindings(allFindings).replace(/\n$/, ""));
  }
  if (adv.length > 0) {
    lines.push(
      `${styles.title("Advisories")} (publish proceeds; review for follow-up):`,
    );
    lines.push(formatAuditFindings(adv).replace(/\n$/, ""));
  }
  return `${lines.join("\n")}\n`;
}
