/**
 * CLI-side devdocs data. Most content is imported directly from
 * `@localpulse/cli/docs` (the single source of truth alongside `help.ts`).
 * This file wires those imports into the shapes the `/dev` rendering code
 * expects, plus frontend-only prose (install points, auth points) that does
 * not belong in the CLI package.
 *
 * Do not add hand-rolled CLI command/flag/schema data here. If something is
 * missing on `/dev`, add it to `packages/lp-cli/src/docs/commands.ts` and
 * surface it here via a re-export or derivation.
 */

import {
  AUDIT_CHECKS,
  AUDIT_DESCRIPTION,
  AUDIT_EXAMPLE,
  AUDIT_JSON_NOTE,
  buildAgentReference as buildCliAgentReference,
  CHARTER_SECTIONS,
  CLI_VERSION,
  COMMANDS,
  commandById,
  commandsSupportingJson,
  EDITABLE_EVENT_FIELDS,
  ENV_VARS,
  EXIT_CODES,
  extractCharterSectionFrom,
  GLOBAL_FLAGS,
  PUBLISH_COMMAND,
  PUBLISH_MEDIA_TYPES,
  PUBLISH_QUALITY_TIPS,
  SCHEMA_SECTIONS,
} from "@localpulse/cli/docs";
import type { Command } from "@localpulse/cli/docs";
import charterMdRaw from "@localpulse/api-contracts/docs/draft-quality.md?raw";

import { TOOL_DOCS } from "./mcpContent";
import type { NavItem } from "./types";

// ---------------------------------------------------------------------------
// Nav
// ---------------------------------------------------------------------------

// CLI tab sidebar nav, in onboarding order. The full editorial charter is
// a separate top-level tab (see CHARTER_NAV_ITEMS below).
export const CLI_NAV_ITEMS: NavItem[] = [
  { id: "cli-install", label: "Install" },
  { id: "cli-auth", label: "Authentication" },
  { id: "cli-drafts", label: "Drafts" },
  { id: "cli-drafts-guide", label: "Drafts guide" },
  { id: "cli-drafts-lint", label: "Drafts lint" },
  { id: "cli-drafts-delete", label: "Drafts delete" },
  { id: "cli-publish", label: "Publish" },
  { id: "cli-search", label: "Search" },
  { id: "cli-edit", label: "Edit" },
  { id: "cli-config", label: "Config" },
];

// Charter tab nav — one entry per `## <heading>` in draft-quality.md. Derived
// directly from CHARTER_SECTIONS so renaming a heading propagates everywhere.
// Labels are Title Cased for the sidebar; ids stay lowercase to match the
// h2 slug anchors emitted by `charterMarkdownRenderer`.
export const CHARTER_NAV_ITEMS: NavItem[] = CHARTER_SECTIONS.map((s) => ({
  id: s.id,
  label: titleCase(s.label),
}));

function titleCase(s: string): string {
  return s.length === 0 ? s : s[0]!.toUpperCase() + s.slice(1);
}

// ---------------------------------------------------------------------------
// Re-exports from the CLI docs module (single source of truth)
// ---------------------------------------------------------------------------

export {
  AUDIT_CHECKS,
  AUDIT_DESCRIPTION,
  AUDIT_EXAMPLE,
  AUDIT_JSON_NOTE,
  CHARTER_SECTIONS,
  CLI_VERSION,
  COMMANDS,
  commandById,
  commandsSupportingJson,
  EDITABLE_EVENT_FIELDS,
  ENV_VARS,
  EXIT_CODES,
  GLOBAL_FLAGS,
  PUBLISH_COMMAND,
  PUBLISH_MEDIA_TYPES,
  PUBLISH_QUALITY_TIPS,
  SCHEMA_SECTIONS,
};

export type { Command };

/**
 * Raw editorial charter markdown. Loaded via Vite's `?raw` query — same file
 * the CLI reads, so `/dev`'s Charter section and `localpulse drafts guide`
 * always display identical copy.
 */
export const CHARTER_MD: string = charterMdRaw;

export function extractCharterSection(name: string): string | null {
  return extractCharterSectionFrom(CHARTER_MD, name);
}

// ---------------------------------------------------------------------------
// Backward-compat `CLI_*` aliases for the existing CliDocSections.tsx
// renderer. These are retained so Phase 3 wiring is mechanical — Phase 6
// rewrites the renderer to iterate COMMANDS and most of these can be dropped.
// ---------------------------------------------------------------------------

export const CLI_AUDIT_CHECKS = AUDIT_CHECKS;
export const CLI_AUDIT_DESCRIPTION = AUDIT_DESCRIPTION;
export const CLI_AUDIT_EXAMPLE = AUDIT_EXAMPLE;
export const CLI_AUDIT_JSON_NOTE = AUDIT_JSON_NOTE;
export const CLI_EVENT_JSON_SECTIONS = SCHEMA_SECTIONS;
export const CLI_EDIT_EVENT_FIELDS = EDITABLE_EVENT_FIELDS;
export const CLI_EXIT_CODES = EXIT_CODES;
export const CLI_PUBLISH_QUALITY_TIPS = PUBLISH_QUALITY_TIPS;
export const CLI_PUBLISH_MEDIA_TYPES = PUBLISH_MEDIA_TYPES;
export const CLI_PUBLISH_MODES = PUBLISH_COMMAND.modes ?? [];

/**
 * Publish flags as `{flag, description}` tuples with `--help` filtered out
 * (help is implicit in the rendering). Derived from the CLI docs so new or
 * renamed flags propagate automatically.
 */
export const CLI_PUBLISH_FLAGS = (PUBLISH_COMMAND.flags ?? [])
  .filter((f) => f.name !== "--help")
  .map((f) => ({ flag: f.name, description: f.description }));

export const CLI_PUBLISH_EXAMPLES = {
  publish: "localpulse publish event.json poster.jpg",
  extras: "localpulse publish event.json poster.jpg flyer.png clip.mp4",
  force: "localpulse publish event.json poster.jpg --force",
  dryRun: "localpulse publish event.json poster.jpg --dry-run",
  json: "localpulse publish event.json poster.jpg --json",
  pipe: "cat event.json | localpulse publish - poster.jpg",
} as const;

// Frontend-only UI copy — not in the CLI docs module. Each bullet teaches
// a single install/auth concept; keep them short (they render in a list).

export const CLI_INSTALL_POINTS = [
  "Install via bunx (zero-install): `bunx @localpulse/cli --help`.",
  "Or install globally: `bun add -g @localpulse/cli` — then use `localpulse` directly.",
  "Three environment variables are available: `LP_TOKEN` (override stored auth token), `LP_API_URL` (override API base URL, default `https://localpulse.nl`), and `XDG_CONFIG_HOME` (override config directory, default `~/.config`).",
] as const;

export const CLI_AUTH_POINTS = [
  "Create a CLI token on this page using the token setup button above.",
  "Run `localpulse auth login --token <token>` to store it. Without `--token`, the CLI prompts interactively. Pass `--api-url <url>` to override the API base URL.",
  "Tokens follow the format `lp_cli_<uuid>_<secret>` and are stored at `~/.config/localpulse/credentials.json`.",
  "Set `LP_TOKEN` as an environment variable to skip stored credentials (useful in CI).",
  "Run `localpulse auth status` to verify your token is valid and see which account is authenticated.",
  "Run `localpulse auth logout` to remove stored credentials.",
] as const;

export const CLI_SEARCH_POINTS = [
  "Usage: `localpulse search <query>` — returns upcoming events by default.",
  "`--city <text>` — filter results by city.",
  "`--date today|weekend|upcoming` — filter by time intent (default: upcoming).",
  "`--tz <timezone>` — IANA timezone, required when using `--date`.",
  "`--all` — include past events (overrides the default upcoming filter).",
  "`--json` — output structured JSON for programmatic use.",
  "`--limit <n>` — results per page (1-25, default 10).",
  "`--cursor <n>` — pagination offset for additional pages.",
] as const;

export const CLI_SEARCH_EXAMPLE = `localpulse search "techno amsterdam" --city Amsterdam --date weekend --tz Europe/Amsterdam`;

export const CLI_DRAFTS_POINTS = [
  "Usage: `localpulse drafts list` — list your event submission drafts and their status.",
  "Usage: `localpulse drafts create <event.json> <poster.jpg>` — create a draft without publishing.",
  "Usage: `localpulse drafts edit <draft_id> --set key=value` — patch a draft in place (audit warns, never blocks).",
  "`drafts list --status <uploading|processing|ready|failed>` — filter drafts by status.",
  "`drafts list --json` — output structured JSON with draft details and status counts.",
  "`drafts create` uploads media and sets the draft to \"ready\" status. Audit warnings print but don't block.",
  "`drafts edit` auto-routes `--set` keys: top-level draft fields (status, error_message, urls, ticket_url, location_hint, extra_context, metadata) patch directly; every other key merges into `event_data`. Entities stay webapp-managed.",
  "Each draft shows its ID, status, last updated time, event title (if set), and a link to the web editor.",
  "Iterate offline with `localpulse drafts lint event.json` — see the Editorial charter tab for the rules it enforces.",
] as const;

export const CLI_DRAFTS_EXAMPLE = `# List drafts
localpulse drafts list --status ready --json

# Create a draft without publishing
localpulse drafts create event.json poster.jpg

# Patch a draft in place
localpulse drafts edit <draft_id> --set title="New Title"
localpulse drafts edit <draft_id> --set status=failed --set error_message="manual"`;

export const CLI_EDIT_POINTS = [
  "Usage: `localpulse edit <poster_id>` — view all editable fields for a published event.",
  "`--set key=value` — update one or more fields. Repeat for multiple fields.",
  "Values are auto-parsed: `true`/`false` as boolean, `null` as null, `[...]`/`{...}` as JSON, everything else as string.",
  "`--json` — output structured JSON for programmatic use.",
  "All edit operations require a CLI token with `write` scope.",
] as const;

export const CLI_EDIT_EXAMPLES = {
  editable: `# View editable fields
localpulse edit <poster_id>`,
  patchEvent: `# Update event title
localpulse edit <poster_id> --set title="Updated Title"

# Mark as sold out
localpulse edit <poster_id> --set is_sold_out=true

# Update multiple fields at once
localpulse edit <poster_id> --set title="New Name" --set is_cancelled=false

# Set tags (JSON array)
localpulse edit <poster_id> --set 'tags=["techno","house"]'`,
} as const;

// ---------------------------------------------------------------------------
// Agent-readable reference ("Copy Reference" button)
// ---------------------------------------------------------------------------

/**
 * Combines the MCP-side developer reference with the CLI-side reference
 * built from `@localpulse/cli/docs#buildAgentReference`. Agents copy this
 * verbatim; every CLI subcommand, flag, schema field, and exit code
 * therefore stays in sync with whatever the CLI actually ships.
 */
export function buildAgentReference(serverUrl: string): string {
  const toolLines = TOOL_DOCS.map(
    (t) =>
      `${t.name}\n  ${t.purpose}\n  Args: ${t.arguments.join(", ")}\n  ${t.notes.join(". ")}`,
  ).join("\n\n");

  const mcpBlock = `Local Pulse Developer Reference

MCP Endpoint: ${serverUrl}
Transport: JSON-RPC over Streamable HTTP
Auth: Public read-only (no token needed for MCP)

Tools:
${toolLines}
`;

  return `${mcpBlock}\n${buildCliAgentReference()}`;
}
