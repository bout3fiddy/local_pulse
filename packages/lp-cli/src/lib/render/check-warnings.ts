import type { AuditFinding } from "../audit";
import { formatAuditFindings } from "../audit";
import type { Styles } from "./styles";

export function formatCheckWarnings(warnings: AuditFinding[], styles: Styles): string {
  if (warnings.length === 0) return "";
  return `${styles.warn("Check warnings (non-blocking):")}\n${formatAuditFindings(warnings)}`;
}
