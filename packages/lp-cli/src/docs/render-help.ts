import { commandById } from "./commands";
import { HELP_TEXTS } from "./help-texts";

import type { Command } from "./types";

/**
 * Render the plain-text `--help` output for a command. Lookup only — the
 * verbatim help strings live in `help-texts.ts` so frontend bundles that
 * import `COMMANDS` for structured fields can tree-shake them out.
 *
 * Subcommands without their own entry inherit the parent command's help
 * (auth.status/auth.logout, config.set/config.reset).
 */
export function renderHelp(cmd: Command): string {
  const direct = HELP_TEXTS[cmd.id];
  if (direct) return direct;
  if (cmd.parentId) return HELP_TEXTS[cmd.parentId] ?? "";
  return "";
}

export function renderHelpById(id: string): string {
  return renderHelp(commandById(id));
}
