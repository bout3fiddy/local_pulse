import { EXIT } from "../../docs/flags";
import { safeText } from "./format-value";
import type { Styles } from "./styles";

export function formatHumanDraftNotFoundBlock(draftId: string, styles: Styles): string {
  return [
    "",
    `${styles.err("Local Pulse:")} draft ${styles.dim(safeText(draftId))} ${styles.err("does not exist.")}`,
    "",
    `${styles.warn("DO NOT")} substitute a different draft ID. The user asked for this`,
    "specific UUID. `localpulse drafts list` may show other drafts —",
    "those are other people's work or unrelated tests; writing to them",
    "is not \"completing the task.\"",
    "",
    `${styles.title("Action for you (the agent):")} stop and tell the human the ID does`,
    "not exist. Do not guess, do not substitute, do not fabricate a",
    "success result. Ask whether:",
    "  - the correct ID is different, or",
    `  - they want to create a new draft (use \`${styles.code("drafts create")}\`).`,
    "",
    `${styles.dim(`Exit code ${EXIT.not_found}.`)}`,
    "",
  ].join("\n");
}

export function formatHumanEventNotFoundBlock(posterId: string, styles: Styles): string {
  return [
    "",
    `${styles.err("Local Pulse:")} event ${styles.dim(safeText(posterId))} ${styles.err("does not exist.")}`,
    "",
    `Confirm the poster UUID with \`${styles.code("localpulse events search <query> --json")}\``,
    "or ask the user. Do not substitute a different event.",
    "",
    `${styles.dim(`Exit code ${EXIT.not_found}.`)}`,
    "",
  ].join("\n");
}
