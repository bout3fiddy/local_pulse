/**
 * Per-command flag whitelist derived from `docs/commands.ts`. Used by
 * `assertNoUnknownFlags` (in `argv.ts`) so an unknown flag like
 * `localpulse events search foo --bogus` is rejected with a clear error
 * instead of being silently ignored.
 *
 * The map is keyed by command ID (`"events/publish"`, `"drafts/create"`,
 * `"auth/login"`, …) and built once at import time. Flags from the
 * structured metadata are stripped of their `--` prefix.
 *
 * Universal flags accepted on every command stay in `UNIVERSAL_FLAGS`.
 *
 * Why not validate inside `parseArgv`? `parseArgv` doesn't know which
 * command is running; the per-command validator is called from each
 * command handler after dispatch.
 */

import {
  AUTH_LOGIN_COMMAND,
  AUTH_LOGOUT_COMMAND,
  AUTH_PARENT_COMMAND,
  AUTH_STATUS_COMMAND,
  CONFIG_PARENT_COMMAND,
  CONFIG_RESET_COMMAND,
  CONFIG_SET_COMMAND,
  DRAFTS_CREATE_COMMAND,
  DRAFTS_DELETE_COMMAND,
  DRAFTS_EDIT_COMMAND,
  DRAFTS_LINT_COMMAND,
  DRAFTS_LIST_COMMAND,
  DRAFTS_PARENT_COMMAND,
  DRAFTS_PUBLISH_COMMAND,
  DRAFTS_SCHEMA_COMMAND,
  EVENTS_EDIT_COMMAND,
  EVENTS_PARENT_COMMAND,
  EVENTS_PUBLISH_COMMAND,
  EVENTS_SEARCH_COMMAND,
  EVENTS_SHOW_COMMAND,
} from "../../docs/commands";
import type { Command, Flag } from "../../docs/types";
import { assertNoUnknownFlags, type ParsedArgv } from "./argv";

/**
 * Per-command key shape: top-level commands by id, subcommands as
 * `<parent>/<sub>` matching how each command's router dispatches.
 *
 * Typed so a typo at the call site (`validateFlags(parsed,
 * "drafts/lst", …)`) surfaces at compile time instead of as a
 * runtime "no whitelist registered" error.
 */
export type CommandKey =
  | "events"
  | "events/publish"
  | "events/search"
  | "events/show"
  | "events/edit"
  | "drafts"
  | "drafts/list"
  | "drafts/create"
  | "drafts/edit"
  | "drafts/schema"
  | "drafts/lint"
  | "drafts/delete"
  | "drafts/publish"
  | "auth"
  | "auth/login"
  | "auth/status"
  | "auth/logout"
  | "config"
  | "config/set"
  | "config/reset";

/**
 * Flags accepted on every command. `--help` and `--json` are universal
 * by construction; `--quiet` is a piping-friendly stdout projection
 * supported on every output-producing command (it's a no-op where the
 * command emits no records).
 */
const UNIVERSAL_FLAGS: ReadonlySet<string> = new Set(["help", "json", "quiet"]);

/**
 * Flags that were intentionally removed in past releases. When a caller
 * still passes one (because they're on stale help text or fabricating
 * an override), surface the specific removal message instead of the
 * generic "unknown flag" message — the agent should know there's no
 * replacement, not just that the flag is unknown.
 */
const REMOVED_FLAGS: ReadonlyMap<string, string> = new Map([
  [
    "force",
    "`--force` has been removed. There is no audit bypass: fix the finding in the event JSON, or for music-specific gates on non-music events declare `is_music_event: false`.",
  ],
  [
    "dismiss-embeds-warning",
    "--dismiss-embeds-warning has been removed. There is no per-invocation override for music-specific audits. For non-music events, declare `is_music_event: false` in the event JSON; for music events, fix the finding (add a canonical embed or a performer/entity).",
  ],
  [
    "dismiss-entities-warning",
    "--dismiss-entities-warning has been removed. There is no per-invocation override for music-specific audits. For non-music events, declare `is_music_event: false` in the event JSON; for music events, fix the finding (add a canonical embed or a performer/entity).",
  ],
  [
    "reuse-poster",
    "`--reuse-poster` has been removed. Poster reuse always blocks publish: a text reason is reward-hackable. Recurring residencies should crop, recolour, or re-shoot the master poster per occurrence.",
  ],
  [
    "check-links",
    "`--check-links` has been removed. Embed-URL liveness probes (Spotify / SoundCloud / YouTube oEmbed; Bandcamp HEAD) now run unconditionally on every audit-running surface (`drafts create`, `drafts edit --set`, `drafts lint`, `events publish`). There is no opt-in or opt-out — the CLI is online-by-design.",
  ],
]);

function flagNamesFor(cmd: Command): ReadonlySet<string> {
  const set = new Set<string>(UNIVERSAL_FLAGS);
  for (const flag of (cmd.flags ?? []) as readonly Flag[]) {
    set.add(stripPrefix(flag.name));
  }
  return set;
}

function stripPrefix(name: string): string {
  return name.replace(/^--/, "");
}

/**
 * Per-command flag whitelist. The key shape is:
 *  - `"events/<sub>"` for `localpulse events <sub>` (publish/search/edit)
 *  - `"drafts/<sub>"` for `localpulse drafts <sub>`
 *  - `"auth/<sub>"` for `localpulse auth <sub>`
 *  - `"config"` for the bare `localpulse config` listing
 *  - `"config/<sub>"` for config subcommands
 */
export const KNOWN_FLAGS: ReadonlyMap<CommandKey, ReadonlySet<string>> = new Map([
  ["events", flagNamesFor(EVENTS_PARENT_COMMAND)],
  ["events/publish", flagNamesFor(EVENTS_PUBLISH_COMMAND)],
  ["events/search", flagNamesFor(EVENTS_SEARCH_COMMAND)],
  ["events/show", flagNamesFor(EVENTS_SHOW_COMMAND)],
  ["events/edit", flagNamesFor(EVENTS_EDIT_COMMAND)],
  ["drafts", flagNamesFor(DRAFTS_PARENT_COMMAND)],
  ["drafts/list", flagNamesFor(DRAFTS_LIST_COMMAND)],
  ["drafts/create", flagNamesFor(DRAFTS_CREATE_COMMAND)],
  ["drafts/edit", flagNamesFor(DRAFTS_EDIT_COMMAND)],
  ["drafts/schema", flagNamesFor(DRAFTS_SCHEMA_COMMAND)],
  ["drafts/lint", flagNamesFor(DRAFTS_LINT_COMMAND)],
  ["drafts/delete", flagNamesFor(DRAFTS_DELETE_COMMAND)],
  ["drafts/publish", flagNamesFor(DRAFTS_PUBLISH_COMMAND)],
  ["auth", flagNamesFor(AUTH_PARENT_COMMAND)],
  ["auth/login", flagNamesFor(AUTH_LOGIN_COMMAND)],
  ["auth/status", flagNamesFor(AUTH_STATUS_COMMAND)],
  ["auth/logout", flagNamesFor(AUTH_LOGOUT_COMMAND)],
  ["config", flagNamesFor(CONFIG_PARENT_COMMAND)],
  ["config/set", flagNamesFor(CONFIG_SET_COMMAND)],
  ["config/reset", flagNamesFor(CONFIG_RESET_COMMAND)],
]);

export function knownFlagsFor(commandKey: CommandKey): ReadonlySet<string> {
  // Map is built from a literal of every `CommandKey` variant, so
  // lookup is total — no nullable return.
  return KNOWN_FLAGS.get(commandKey)!;
}

export function validateFlags(
  parsed: ParsedArgv,
  commandKey: CommandKey,
  humanLabel: string,
): void {
  // Removed-flag rejection runs first so the specific removal message
  // wins over the generic "unknown flag" envelope. Without this, an
  // agent on stale help text who passes `--force` gets told the flag is
  // unknown — true, but unhelpful: they need to know there is no
  // replacement.
  for (const [name, message] of REMOVED_FLAGS) {
    if (parsed.options.has(name)) {
      throw new Error(message);
    }
  }
  assertNoUnknownFlags(parsed, humanLabel, knownFlagsFor(commandKey));
}
