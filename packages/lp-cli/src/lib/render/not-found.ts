import { EXIT } from "../../docs/flags";
import { safeText } from "./format-value";
import type { Styles } from "./styles";

export function formatHumanEventNotFoundBlock(
  posterId: string,
  styles: Styles,
): string {
  return [
    "",
    `${styles.err("Local Pulse:")} event ${styles.dim(safeText(posterId))} ${styles.err("does not exist.")}`,
    "",
    `Confirm the poster UUID with \`${styles.code("localpulse events list --json")}\`.`,
    "",
    `${styles.dim(`Exit code ${EXIT.not_found}.`)}`,
    "",
  ].join("\n");
}
