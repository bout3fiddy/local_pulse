import { AUDIT_CHECKS } from "./audit";
import {
  AUTH_LOGIN_COMMAND,
  AUTH_LOGOUT_COMMAND,
  AUTH_STATUS_COMMAND,
  CONFIG_PARENT_COMMAND,
  DRAFTS_CREATE_COMMAND,
  DRAFTS_DELETE_COMMAND,
  DRAFTS_LINT_COMMAND,
  DRAFTS_LIST_COMMAND,
  DRAFTS_SCHEMA_COMMAND,
  EVENTS_EDIT_COMMAND,
  EVENTS_PUBLISH_COMMAND,
  EVENTS_SEARCH_COMMAND,
  EVENTS_SHOW_COMMAND,
} from "./commands";
import { AUDIT_RULES } from "@localpulse/api-contracts/audit";
import { EXIT_CODES } from "./flags";
import { EDITABLE_EVENT_FIELDS, SCHEMA_SECTIONS } from "./schema";
import { CLI_VERSION } from "./version";

import type { Command } from "./types";

/**
 * Agent-readable reference for the CLI. Rendered from the COMMANDS metadata so
 * every subcommand, flag, and schema field on `/dev` also shows up in the text
 * agents copy from the "Copy Reference" button — zero hand-maintenance.
 *
 * The frontend wraps this with a matching MCP reference block in
 * `services/public-runtime/src/content/devdocs/cliContent.ts`.
 */
export function buildAgentReference(): string {
  return [
    `CLI: localpulse (v${CLI_VERSION})`,
    "",
    "  Events:",
    `    ${EVENTS_PUBLISH_COMMAND.usage}`,
    ...flagLines(EVENTS_PUBLISH_COMMAND),
    `    ${EVENTS_SEARCH_COMMAND.usage}`,
    `    ${EVENTS_SHOW_COMMAND.usage}`,
    `    ${EVENTS_EDIT_COMMAND.usage}`,
    "",
    "  Drafts:",
    `    ${DRAFTS_LIST_COMMAND.usage}`,
    `    ${DRAFTS_CREATE_COMMAND.usage}`,
    `    ${DRAFTS_SCHEMA_COMMAND.usage}`,
    `    ${DRAFTS_LINT_COMMAND.usage}`,
    `    ${DRAFTS_DELETE_COMMAND.usage}`,
    "",
    "  Auth:",
    `    ${AUTH_LOGIN_COMMAND.usage}`,
    `    ${AUTH_STATUS_COMMAND.usage}`,
    `    ${AUTH_LOGOUT_COMMAND.usage}`,
    "",
    "  Config:",
    `    ${CONFIG_PARENT_COMMAND.usage}`,
    "    localpulse config set api-url <url>",
    "    localpulse config reset",
    "",
    "Event JSON schema (EventDraftData):",
    ...SCHEMA_SECTIONS.flatMap((section) => [
      `  ${section.name}:`,
      ...section.fields.map((field) => `    ${stripBackticks(field)}`),
    ]),
    "",
    "Quality audit (blocks publish on any finding; warns on drafts create). Music-specific gates (embeds, performers/entities) are skipped when the JSON declares `is_music_event: false`; there is no per-invocation override flag:",
    ...AUDIT_CHECKS.map(
      (check) =>
        `  ${check.section}: required ${stripBackticks(check.required)} — ${stripBackticks(check.checks)}`,
    ),
    "",
    "Audit rule registry (each finding ships a `rule_id` matching one entry below; `inline_rule` and `charter_anchor` ride along on the finding so the rule is self-teaching at the failure site):",
    ...AUDIT_RULES.map(
      (rule) =>
        `  ${rule.id} [charter:${rule.charter_anchor}, ${rule.severity}] — ${stripBackticks(rule.inline_rule)}`,
    ),
    "",
    "Editable fields (localpulse events edit --set):",
    ...EDITABLE_EVENT_FIELDS.map(
      (field) =>
        `  ${field.field}: ${field.type}${field.constraint ? ` (${field.constraint})` : ""}`,
    ),
    "",
    "Auth:",
    "  Token format: lp_cli_<uuid>_<secret>",
    "  Credentials: ~/.config/localpulse/credentials.json",
    "  Env vars: LP_TOKEN (auth override), LP_API_URL (endpoint override)",
    "",
    `Exit codes: ${EXIT_CODES.map((e) => `${e.code}=${shortExitMeaning(e.meaning)}`).join(", ")}`,
    "All commands accept `--json` for structured output. The flag must follow the command name (e.g. `localpulse events publish event.json poster.jpg --json`). `--quiet` (`-q`) collapses success stdout to one bare value per line for piping.",
  ].join("\n");
}

function flagLines(cmd: Command): string[] {
  return (cmd.flags ?? [])
    .filter((f) => f.name !== "--help")
    .map((f) => `    ${f.name}${f.value ? ` ${f.value}` : ""}  ${f.description}`);
}

function stripBackticks(s: string): string {
  return s.replace(/`/g, "");
}

// EXIT_CODES meanings are prose paragraphs sized for the `--help` and `/dev`
// tables; agent-reference needs a single-clause summary so the line stays
// scannable. Trim at the first em-dash or semicolon (both are the canonical
// separators between headline and remediation copy).
function shortExitMeaning(meaning: string): string {
  const cut = meaning.search(/[—;]/);
  return (cut === -1 ? meaning : meaning.slice(0, cut)).trim();
}
