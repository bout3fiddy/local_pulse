import { describeProvidersSlashed } from "@localpulse/api-contracts";

import { AUDIT_DESCRIPTION, AUDIT_EXAMPLE, AUDIT_JSON_NOTE, PUBLISH_MEDIA_TYPES, PUBLISH_QUALITY_TIPS } from "./audit";
import { EXIT_CODES, GLOBAL_FLAGS } from "./flags";
import { SCHEMA_SECTIONS, EDITABLE_EVENT_FIELDS } from "./schema";

import type { Command, Example, Flag } from "./types";

const MUSIC_PROVIDERS_SLASHED = describeProvidersSlashed(
  (p) => p.category === "music",
);

/**
 * Every user-invokable command and subcommand the CLI ships. Each entry
 * exposes structured fields (usage, args, flags, examples, modes, `*Ref`
 * flags) consumed by the devdocs page rendering and `buildAgentReference()`.
 *
 * The verbatim `--help` text lives in `./help-texts.ts` (keyed by Command.id)
 * so frontend bundles importing only structured fields can tree-shake it.
 * `commands.test.ts` cross-checks that every flag declared here appears in
 * the matching HELP_TEXTS entry and vice versa.
 */

export const PUBLISH_COMMAND: Command = {
  id: "publish",
  label: "Publish",
  summary: "Publish an event (audit-blocking; run `drafts lint` first)",
  usage: "localpulse publish <event.json> <poster.jpg> [extra1] [extra2]",
  args: [
    {
      name: "event.json",
      required: true,
      description: 'Path to a JSON file matching the EventDraftData schema (or "-" for stdin).',
      stdin: true,
    },
    {
      name: "poster.jpg",
      required: true,
      description:
        "Primary poster image. JPEG / PNG / WebP / MP4 (video). ≥20 KB, ≥600×600 px, aspect ≤4:1; known-placeholder hashes and intra-session reuse are rejected. See the poster-media section in `localpulse drafts guide`.",
    },
    {
      name: "extra1..2",
      description: "Up to 2 additional media files (image or video).",
    },
  ],
  flags: [
    { name: "--dry-run", description: "Validate and audit locally; no upload." },
    {
      name: "--dismiss-embeds-warning",
      description:
        'Waive the "missing embed_urls" audit finding. Required value is a written reason of ≥20 chars: `--dismiss-embeds-warning="<reason>"`. Recorded on the event audit trail.',
    },
    {
      name: "--dismiss-entities-warning",
      description:
        'Waive the "missing performers / entities" audit finding. Required value is a written reason of ≥20 chars: `--dismiss-entities-warning="<reason>"`. Recorded on the event audit trail.',
    },
    {
      name: "--reuse-poster",
      description:
        'Waive the intra-session poster-reuse finding (e.g. recurring residency that legitimately reuses one master poster). Required value is a written reason of ≥20 chars: `--reuse-poster="<reason>"`. Does not waive other poster-content findings (size, dimension, placeholder hash).',
    },
    { name: "--json", description: "Print structured JSON to stdout instead of human text." },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse publish event.json poster.jpg" },
    { command: "localpulse publish event.json poster.jpg flyer.png clip.mp4" },
    { command: "cat event.json | localpulse publish - poster.jpg" },
    { command: "localpulse publish event.json poster.jpg --dry-run" },
    {
      command:
        'localpulse publish event.json poster.jpg --dismiss-embeds-warning="No artist socials on this venue page"',
    },
    { command: "localpulse publish event.json poster.jpg --json" },
  ],
  modes: [
    {
      flag: "(default)",
      label: "Publish",
      description: "Validates, audits, uploads media, and publishes the event in one step.",
    },
    {
      flag: "--dismiss-embeds-warning / --dismiss-entities-warning",
      label: "Scoped dismissal",
      description:
        "Waives a specific dismissible finding (missing embeds / missing performers or entities) with a 20+ char reason. The reason is stored in the audit log. Non-dismissible findings (past dates, URL shape, etc.) must be fixed in the draft.",
    },
    {
      flag: "--dry-run",
      label: "Validate",
      description: "Runs schema validation and quality audit locally without uploading anything.",
    },
  ],
  auditBlocks: true,
  schemaRef: true,
  auditRef: true,
  mediaTypesRef: true,
  charterRef: true,
  checklist: [
    "description: 1–2 sentence hook, not a copy of paragraph[0].",
    "description_paragraphs: 2–3 sentences, ≤60 words, ≤200 chars. Event copy is about the EVENT, not the performer's biography. No logistics (doors/start/end) — those live in lineup_text. No inline separators (·, |, –, —, •, /) — use sentences or newlines.",
    "entities: only create one when there's a canonical link. Venues, venue rooms, absent actors, dead composers, and redundant band members do NOT get entities.",
    `embed_urls: music events carry at least one ${MUSIC_PROVIDERS_SLASHED} link. Never invent URLs — omit if uncertain.`,
    "ticketing_url: the real buy flow, not the event detail page.",
    "tags: no venue names / rooms / event titles.",
  ],
  flow: [
    "Validate event JSON schema",
    "Run quality audit — blocks if non-dismissible issues found; scoped --dismiss-*-warning flags waive specific dismissible findings",
    "POST /api/drafts                         (create draft)",
    "POST /api/drafts/{id}/media (per file)   (upload primary + extras)",
    "PATCH /api/drafts/{id}                   (set event_data = parsed JSON)",
    "POST /api/drafts/{id}/publish            (dedupe + insert)",
  ],




};

export const DRAFTS_PARENT_COMMAND: Command = {
  id: "drafts",
  label: "Drafts",
  summary: "Create, list, inspect, edit, or delete submission drafts",
  usage: "localpulse drafts <list|create|edit|guide|lint|delete> [options]",
  subcommands: [
    "drafts.list",
    "drafts.create",
    "drafts.edit",
    "drafts.guide",
    "drafts.lint",
    "drafts.delete",
  ],
  examples: [
    { command: "localpulse drafts list" },
    { command: "localpulse drafts list --status failed" },
    { command: "localpulse drafts guide" },
    { command: "localpulse drafts guide --section entities" },
    { command: "localpulse drafts lint event.json" },
    { command: "localpulse drafts create event.json poster.jpg" },
    { command: 'localpulse drafts edit abc-123 --set title="New Title"' },
    { command: "localpulse drafts delete abc-123" },
  ],



};

export const DRAFTS_LIST_COMMAND: Command = {
  id: "drafts.list",
  parentId: "drafts",
  label: "List drafts",
  navLabel: "List",
  summary: "List your event submission drafts and their status",
  usage: "localpulse drafts list [options]",
  flags: [
    {
      name: "--status",
      value: "<uploading|processing|ready|failed>",
      description: "Filter by status",
    },
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: "localpulse drafts list" },
    { command: "localpulse drafts list --status failed" },
    { command: "localpulse drafts list --json" },
    { command: "localpulse drafts list --json | jq '.counts'" },
  ],
};

export const DRAFTS_CREATE_COMMAND: Command = {
  id: "drafts.create",
  parentId: "drafts",
  label: "Create draft",
  navLabel: "Create",
  summary: "Create a draft without publishing (audit warns but never blocks)",
  usage: "localpulse drafts create <event.json> <poster.jpg> [extra1] [extra2]",
  args: [
    {
      name: "event.json",
      required: true,
      description: 'Path to a JSON file matching the EventDraftData schema (or "-" for stdin).',
      stdin: true,
    },
    {
      name: "poster.jpg",
      required: true,
      description:
        "Primary poster image. JPEG / PNG / WebP / MP4 (video). ≥20 KB, ≥600×600 px, aspect ≤4:1; known-placeholder hashes and intra-session reuse are rejected. See the poster-media section in `localpulse drafts guide`.",
    },
    {
      name: "extra1..2",
      description: "Up to 2 additional media files (image or video).",
    },
  ],
  flags: [
    { name: "--dry-run", description: "Validate and audit locally; no upload." },
    {
      name: "--dismiss-embeds-warning",
      description:
        'Waive the "missing embed_urls" warning with a written reason of ≥20 chars: `--dismiss-embeds-warning="<reason>"`. Drafts don\'t block on this (it\'s a warn), but passing the flag annotates the draft so reviewers see the rationale.',
    },
    {
      name: "--dismiss-entities-warning",
      description:
        'Waive the "missing performers / entities" warning: `--dismiss-entities-warning="<reason>"` (reason ≥20 chars).',
    },
    {
      name: "--reuse-poster",
      description:
        'Acknowledge intra-session poster reuse (drafts create warns; this flag annotates the warning with a written reason of ≥20 chars: `--reuse-poster="<reason>"`).',
    },
    { name: "--json", description: "Print structured JSON to stdout instead of human text." },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse drafts create event.json poster.jpg" },
    { command: "localpulse drafts create event.json poster.jpg --dry-run" },
    { command: "localpulse drafts create event.json poster.jpg --json" },
  ],
  auditBlocks: false,
  schemaRef: true,
  auditRef: true,
  mediaTypesRef: true,
  charterRef: true,
  checklist: [
    "description: 1–2 sentence hook, not a copy of paragraph[0].",
    "description_paragraphs: 2–3 sentences, ≤60 words, ≤200 chars. Event copy is about the EVENT, not the performer's biography. No logistics (doors/start/end) — those live in lineup_text. No inline separators (·, |, –, —, •, /) — use sentences or newlines.",
    "entities: only create one when there's a canonical link. Venues, venue rooms, absent actors, dead composers, and redundant band members do NOT get entities.",
    `embed_urls: music events carry exactly ONE ${MUSIC_PROVIDERS_SLASHED} link — the headliner's. Never invent URLs — omit if uncertain.`,
    "ticketing_url: the real buy flow, not the event detail page.",
    "tags: no venue names / rooms / event titles.",
  ],


};

export const DRAFTS_EDIT_COMMAND: Command = {
  id: "drafts.edit",
  parentId: "drafts",
  label: "Edit draft",
  navLabel: "Edit",
  summary: "View and update a draft's fields in place (audit warns, never blocks)",
  usage: "localpulse drafts edit <draft_id> [options]",
  args: [
    {
      name: "draft_id",
      required: true,
      description: "UUID of the draft to view or update.",
    },
  ],
  flags: [
    { name: "--set", value: "key=value", description: "Set a field (repeatable for multiple fields)" },
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { label: "View current fields", command: "localpulse drafts edit abc-123" },
    {
      label: "Update event_data fields",
      command: 'localpulse drafts edit abc-123 --set title="New Title"',
    },
    {
      label: "Set tags (JSON array)",
      command: `localpulse drafts edit abc-123 --set 'tags=["techno","house"]'`,
    },
    {
      label: "Update top-level draft fields",
      command: 'localpulse drafts edit abc-123 --set status=failed --set error_message="manual"',
    },
    {
      label: "Set entities (JSON array; server normalizes trim + empty links)",
      command:
        'localpulse drafts edit abc-123 --set \'entities=[{"name":"Artist","entity_type":"performer","links":[{"type":"spotify","url":"https://open.spotify.com/artist/..."}]}]\'',
    },
    { label: "JSON output", command: "localpulse drafts edit abc-123 --json" },
  ],
  editableFieldsRef: true,
  auditRef: true,
};

export const DRAFTS_GUIDE_COMMAND: Command = {
  id: "drafts.guide",
  parentId: "drafts",
  label: "Editorial charter",
  navLabel: "Guide",
  summary: "Print the editorial quality charter (CLI-driven teaching surface)",
  usage: "localpulse drafts guide [--section <name>]",
  flags: [
    {
      name: "--section",
      value: "<name>",
      description:
        "Print only one section. Names: architecture, venue, specificity, paragraphs, description, rhythm, mining, voice, entities, embeds, performers, lineup, tags, pricing, translation, integrity, poster-media, workflow.",
    },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse drafts guide" },
    { command: "localpulse drafts guide --section architecture" },
    { command: "localpulse drafts guide --section specificity" },
    { command: "localpulse drafts guide --section voice" },
  ],
  charterRef: true,



};

export const DRAFTS_LINT_COMMAND: Command = {
  id: "drafts.lint",
  parentId: "drafts",
  label: "Lint draft JSON",
  navLabel: "Lint",
  summary: "Schema validate + run quality audit (offline by default; --check-links for network probe)",
  usage: "localpulse drafts lint <event.json> [--check-links]",
  args: [
    {
      name: "event.json",
      required: true,
      description: 'Path to a JSON file matching the EventDraftData schema (or "-" for stdin).',
      stdin: true,
    },
  ],
  flags: [
    {
      name: "--check-links",
      description:
        `Probe each shape-valid ${MUSIC_PROVIDERS_SLASHED} URL against the provider's oEmbed endpoint (when available). Catches fabricated IDs that pass shape validation. Adds network calls.`,
    },
    {
      name: "--poster",
      value: "<path>",
      description:
        "Run the poster-content audit (size floor, dimension floor, placeholder-hash blocklist, aspect-ratio sanity, intra-session reuse) on the given poster file offline.",
    },
    { name: "--json", description: "Print a structured JSON report to stdout." },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse drafts lint event.json" },
    { command: "cat event.json | localpulse drafts lint -" },
    { command: "localpulse drafts lint event.json --check-links" },
    { command: "localpulse drafts lint event.json --poster poster.jpg" },
    { command: "localpulse drafts lint event.json --json | jq '.findings'" },
  ],
  auditRef: true,




};

export const DRAFTS_DELETE_COMMAND: Command = {
  id: "drafts.delete",
  parentId: "drafts",
  label: "Delete draft",
  navLabel: "Delete",
  summary: "Delete a draft by ID (used for local iteration rollback)",
  usage: "localpulse drafts delete <draft_id>",
  args: [
    {
      name: "draft_id",
      required: true,
      description: "UUID of the draft to delete.",
    },
  ],
  flags: [
    { name: "--json", description: "Output structured JSON." },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse drafts delete 9c55138b-67bd-4e58-bbfe-42fd3624c645" },
    {
      command: "localpulse drafts list --json | jq -r '.drafts[].id' | xargs -n1 localpulse drafts delete",
    },
  ],
};

export const SEARCH_COMMAND: Command = {
  id: "search",
  label: "Search",
  summary: "Search upcoming events",
  usage: "localpulse search <query> [options]",
  args: [
    { name: "query", required: true, description: "Free-text search query" },
  ],
  flags: [
    { name: "--city", value: "<text>", description: "Filter by city" },
    {
      name: "--date",
      value: "<today|weekend|upcoming>",
      description: "Time intent filter (default: upcoming)",
    },
    { name: "--tz", value: "<timezone>", description: "IANA timezone (requires --date)" },
    { name: "--all", description: "Include past events" },
    { name: "--json", description: "Output structured JSON" },
    { name: "--limit", value: "<n>", description: "Results per page (1-25, default 10)" },
    { name: "--cursor", value: "<n>", description: "Pagination offset" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: 'localpulse search "amsterdam"' },
    { command: 'localpulse search "techno" --city Amsterdam' },
    { command: 'localpulse search "festival" --date weekend --tz Europe/Amsterdam' },
    { command: 'localpulse search "amsterdam" --all' },
    { command: 'localpulse search "berlin" --json' },
    { command: `localpulse search "amsterdam" --json | jq '.results[].frontend_url'` },
  ],
};

export const EDIT_COMMAND: Command = {
  id: "edit",
  label: "Edit",
  summary: "View and update published event fields",
  usage: "localpulse edit <poster_id> [options]",
  args: [
    { name: "poster_id", required: true, description: "Poster UUID of the published event" },
  ],
  flags: [
    { name: "--set", value: "key=value", description: "Set a field (repeatable for multiple fields)" },
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { label: "View editable fields", command: "localpulse edit abc-123" },
    { label: "Update event title", command: 'localpulse edit abc-123 --set title="Updated Event Name"' },
    { label: "Mark as sold out", command: "localpulse edit abc-123 --set is_sold_out=true" },
    {
      label: "Update multiple fields",
      command: 'localpulse edit abc-123 --set title="New Name" --set is_cancelled=false',
    },
    { label: "Set tags (JSON array)", command: `localpulse edit abc-123 --set 'tags=["techno","house"]'` },
    {
      label: "Replace entities (atomic bulk-replace; one search-blob rebuild)",
      command:
        'localpulse edit abc-123 --set \'entities=[{"name":"Artist","entity_type":"performer","links":[{"type":"spotify","url":"https://open.spotify.com/artist/..."}]}]\'',
    },
    { label: "JSON output for programmatic use", command: "localpulse edit abc-123 --json" },
    { command: 'localpulse edit abc-123 --set title="X" --json' },
  ],
  editableFieldsRef: true,
};

export const AUTH_PARENT_COMMAND: Command = {
  id: "auth",
  label: "Auth",
  summary: "Login, logout, status",
  usage: "localpulse auth <login|logout|status>",
  subcommands: ["auth.login", "auth.status", "auth.logout"],
  examples: [
    { command: "localpulse auth login --token lp_cli_..." },
    { command: "localpulse auth status" },
    { command: "localpulse auth status --json" },
    { command: "localpulse auth logout" },
  ],
};

export const AUTH_LOGIN_COMMAND: Command = {
  id: "auth.login",
  parentId: "auth",
  label: "Login",
  summary: "Authenticate with a Local Pulse CLI token",
  usage: "localpulse auth login [--token <token> | --device]",
  flags: [
    { name: "--token", value: "<token>", description: "Local Pulse CLI token" },
    {
      name: "--device",
      description:
        "Pair via RFC 8628 device-code flow (browser approval; no token paste).",
    },
    { name: "--api-url", value: "<url>", description: "Override API base URL" },
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: "localpulse auth login --token lp_cli_..." },
    { command: "localpulse auth login --token lp_cli_... --json" },
    { command: "LP_TOKEN=lp_cli_... localpulse auth login" },
    {
      label: "Browser-approved pairing (recommended for agents)",
      command: "localpulse auth login --device",
    },
  ],
};

export const AUTH_STATUS_COMMAND: Command = {
  id: "auth.status",
  parentId: "auth",
  label: "Status",
  summary: "Check authentication status and verify token",
  usage: "localpulse auth status [--json]",
  flags: [
    { name: "--json", description: "Output structured JSON" },
  ],
  examples: [
    { command: "localpulse auth status" },
    { command: "localpulse auth status --json" },
  ],
};

export const AUTH_LOGOUT_COMMAND: Command = {
  id: "auth.logout",
  parentId: "auth",
  label: "Logout",
  summary: "Remove stored credentials",
  usage: "localpulse auth logout [--json]",
  flags: [
    { name: "--json", description: "Output structured JSON" },
  ],
  examples: [
    { command: "localpulse auth logout" },
  ],
};

export const CONFIG_PARENT_COMMAND: Command = {
  id: "config",
  label: "Config",
  summary: "View and change CLI configuration (API URL)",
  usage: "localpulse config [command]",
  subcommands: ["config.set", "config.reset"],
  flags: [
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: "localpulse config" },
    { command: "localpulse config set api-url http://localhost:8000" },
    { command: "localpulse config set api-url https://localpulse.nl" },
    { command: "localpulse config reset" },
    { command: "localpulse config --json" },
  ],
};

export const CONFIG_SET_COMMAND: Command = {
  id: "config.set",
  parentId: "config",
  label: "Set API URL",
  navLabel: "Set",
  summary: "Set the API base URL",
  usage: "localpulse config set api-url <url>",
  args: [
    { name: "api-url", required: true, description: 'Literal keyword "api-url".' },
    { name: "url", required: true, description: "New API base URL." },
  ],
  examples: [
    { command: "localpulse config set api-url http://localhost:8000" },
    { command: "localpulse config set api-url https://localpulse.nl" },
  ],
};

export const CONFIG_RESET_COMMAND: Command = {
  id: "config.reset",
  parentId: "config",
  label: "Reset",
  navLabel: "Reset",
  summary: "Reset config to defaults (production endpoint)",
  usage: "localpulse config reset",
  examples: [{ command: "localpulse config reset" }],
};

export const ROOT_COMMAND: Command = {
  id: "root",
  label: "localpulse",
  summary: "Local Pulse CLI — ingest event JSON, search events, manage credentials",
  usage: "localpulse <command> [options]",
  flags: GLOBAL_FLAGS,
  examples: [
    { command: "localpulse auth login --token <token>" },
    { command: 'localpulse search "amsterdam"' },
    { command: "localpulse publish event.json poster.jpg" },
    { command: "localpulse drafts create event.json poster.jpg" },
    { command: "localpulse drafts list" },
    { command: "localpulse drafts guide" },
    { command: "localpulse drafts lint event.json" },
    { command: "localpulse drafts edit <draft_id>" },
    { command: "localpulse edit <poster_id>" },
  ],




};

/**
 * Top-level commands in onboarding order — used by the devdocs CLI nav and
 * by the root-help quick-start listing. Install and Auth come first (needed
 * to talk to the API at all), then the iteration loop starts with Drafts
 * (offline lint → create), followed by Publish (blocking), Search, Edit,
 * and finally Config.
 */
// Top-level commands in onboarding order — used by the devdocs CLI nav and by
// the root-help quick-start listing. "install" is a frontend-only nav entry
// (no `localpulse install` command).
export const TOP_LEVEL_COMMANDS: Command[] = [
  AUTH_PARENT_COMMAND,
  DRAFTS_PARENT_COMMAND,
  PUBLISH_COMMAND,
  SEARCH_COMMAND,
  EDIT_COMMAND,
  CONFIG_PARENT_COMMAND,
];

export const COMMANDS: Command[] = [
  ROOT_COMMAND,
  AUTH_PARENT_COMMAND,
  AUTH_LOGIN_COMMAND,
  AUTH_STATUS_COMMAND,
  AUTH_LOGOUT_COMMAND,
  DRAFTS_PARENT_COMMAND,
  DRAFTS_LIST_COMMAND,
  DRAFTS_CREATE_COMMAND,
  DRAFTS_EDIT_COMMAND,
  DRAFTS_GUIDE_COMMAND,
  DRAFTS_LINT_COMMAND,
  DRAFTS_DELETE_COMMAND,
  PUBLISH_COMMAND,
  SEARCH_COMMAND,
  EDIT_COMMAND,
  CONFIG_PARENT_COMMAND,
  CONFIG_SET_COMMAND,
  CONFIG_RESET_COMMAND,
];

const COMMAND_BY_ID: Record<string, Command> = Object.fromEntries(
  COMMANDS.map((c) => [c.id, c] as const),
);

export function commandById(id: string): Command {
  const cmd = COMMAND_BY_ID[id];
  if (!cmd) throw new Error(`Unknown command id: ${id}`);
  return cmd;
}

export function maybeCommandById(id: string): Command | undefined {
  return COMMAND_BY_ID[id];
}

/** Commands whose handler accepts `--json`. Drives the `/dev` FAQ entry. */
export function commandsSupportingJson(): Command[] {
  return COMMANDS.filter((c) =>
    (c.flags ?? []).some((f) => f.name === "--json"),
  );
}

// Re-export referenced collections so callers can import everything from `./docs`.
export {
  AUDIT_DESCRIPTION,
  AUDIT_EXAMPLE,
  AUDIT_JSON_NOTE,
  EXIT_CODES,
  GLOBAL_FLAGS,
  PUBLISH_MEDIA_TYPES,
  PUBLISH_QUALITY_TIPS,
  SCHEMA_SECTIONS,
  EDITABLE_EVENT_FIELDS,
};

export type { Command, Example, Flag };
