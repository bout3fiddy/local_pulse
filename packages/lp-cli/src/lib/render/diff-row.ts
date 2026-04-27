import { formatDryRunValue } from "../runtime/diff-fields";
import type { FieldChange } from "../runtime/diff-fields";

import type { Styles } from "./styles";

export function formatDryRunRow(change: FieldChange, styles: Styles): string {
  const marker = change.changed ? styles.warn("*") : " ";
  return `  ${marker} ${styles.dim(change.field)}: ${formatDryRunValue(change.before)} ${styles.sep("->")} ${formatDryRunValue(change.after)}`;
}
