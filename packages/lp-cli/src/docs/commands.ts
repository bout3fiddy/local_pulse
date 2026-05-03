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

export const EVENTS_PARENT_COMMAND: Command = {
  id: "events",
  label: "Events",
  summary: "Publish, search, view, and edit events on Local Pulse",
  usage: "localpulse events <publish|search|show|edit> [options]",
  subcommands: ["events.publish", "events.search", "events.show", "events.edit"],
  examples: [
    { command: "localpulse events publish event.json poster.jpg" },
    { command: 'localpulse events search "amsterdam"' },
    { command: "localpulse events show <poster_id>" },
    { command: "localpulse events edit <poster_id> --set is_sold_out=true" },
  ],
};

export const EVENTS_PUBLISH_COMMAND: Command = {
  id: "events.publish",
  parentId: "events",
  label: "Publish",
  navLabel: "Publish",
  summary: "Publish an event (audit-blocking; run `drafts lint` first)",
  usage: "localpulse events publish <event.json> <poster.jpg> [extra1] [extra2]",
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
        "Primary poster image. JPEG / PNG / WebP / MP4 (video). ≥20 KB, ≥600×600 px, aspect ≤4:1; known-placeholder hashes and intra-session reuse are rejected. See the poster-media section of the editorial charter on the `/dev` devdocs page.",
    },
    {
      name: "extra1..2",
      description: "Up to 2 additional media files (image or video).",
    },
  ],
  flags: [
    { name: "--dry-run", description: "Validate and audit locally; no upload." },
    { name: "--json", description: "Print structured JSON to stdout instead of human text." },
    {
      name: "--quiet",
      description:
        "Print just the published event URL to stdout (one line). Short form: `-q`. JSON wins if both flags are passed.",
    },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse events publish event.json poster.jpg" },
    { command: "localpulse events publish event.json poster.jpg flyer.png clip.mp4" },
    { command: "cat event.json | localpulse events publish - poster.jpg" },
    { command: "localpulse events publish event.json poster.jpg --dry-run" },
    { command: "localpulse events publish event.json poster.jpg --json" },
    { command: "localpulse events publish event.json poster.jpg --quiet" },
  ],
  modes: [
    {
      flag: "(default)",
      label: "Publish",
      description: "Validates, audits, uploads media, and publishes the event in one step.",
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
    "description.intro: 1–2 sentences. The hook — names the headliner, the venue space, and one concrete fact (album, year, scene moment).",
    "description.lineup_focus: 1–4 sentences. Who is playing and why this pairing matters tonight (headliner ↔ support).",
    "description.experience_focus: 1–4 sentences. What the night feels like — room character, audience format, time arc (doors → acts → close). No logistics dump (doors/start/end are in event_datetime_ranges; programme detail in lineup_text). No inline separators (·, |, –, —, •, /) — use sentences.",
    "entities: only create one when there's a canonical link. Venues, venue rooms, absent actors, dead composers, and redundant band members do NOT get entities.",
    `embed_urls: music events carry exactly ONE ${MUSIC_PROVIDERS_SLASHED} link — the headliner's. Never invent URLs — omit if uncertain.`,
    "ticketing_url: the real buy flow, not the event detail page.",
    "tags: no venue names / rooms / event titles.",
  ],
  flow: [
    "Validate event JSON schema",
    "Run quality audit — blocks on any finding (declare `is_music_event: false` in the JSON for non-music events instead of bypassing)",
    "POST /api/drafts                         (create draft)",
    "POST /api/drafts/{id}/media (per file)   (upload primary + extras)",
    "PATCH /api/drafts/{id}                   (set event_data = parsed JSON)",
    "POST /api/drafts/{id}/publish            (dedupe + insert)",
  ],




};

export const DRAFTS_PARENT_COMMAND: Command = {
  id: "drafts",
  label: "Drafts",
  summary: "Create, list, inspect, edit, publish, or delete submission drafts",
  usage: "localpulse drafts <list|create|edit|schema|lint|delete|publish> [options]",
  subcommands: [
    "drafts.list",
    "drafts.create",
    "drafts.edit",
    "drafts.schema",
    "drafts.lint",
    "drafts.delete",
    "drafts.publish",
  ],
  examples: [
    { command: "localpulse drafts list" },
    { command: "localpulse drafts list --status failed" },
    { command: "localpulse drafts list --quiet" },
    { command: "localpulse drafts schema" },
    { command: "localpulse drafts schema --field 'entities[].links[].type'" },
    { command: "localpulse drafts lint event.json" },
    { command: "localpulse drafts create event.json poster.jpg" },
    { command: 'localpulse drafts edit abc-123 --set title="New Title"' },
    { command: "localpulse drafts publish abc-123" },
    { command: "localpulse drafts delete abc-123" },
    { command: "localpulse drafts delete --status failed --dry-run" },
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
    {
      name: "--quiet",
      description:
        "Print one draft ID per line (no status, no URL). Short form: `-q`. Pipes cleanly into `xargs -n1 localpulse drafts delete`.",
    },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: "localpulse drafts list" },
    { command: "localpulse drafts list --status failed" },
    { command: "localpulse drafts list --quiet" },
    { command: "localpulse drafts list --status failed --quiet" },
    { command: "localpulse drafts list --json" },
    { command: "localpulse drafts list --json | jq '.counts'" },
  ],
};

export const DRAFTS_CREATE_COMMAND: Command = {
  id: "drafts.create",
  parentId: "drafts",
  label: "Create draft",
  navLabel: "Create",
  summary: "Create a draft without publishing (audit blocks on any finding)",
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
        "Primary poster image. JPEG / PNG / WebP / MP4 (video). ≥20 KB, ≥600×600 px, aspect ≤4:1; known-placeholder hashes and intra-session reuse are rejected. See the poster-media section of the editorial charter on the `/dev` devdocs page.",
    },
    {
      name: "extra1..2",
      description: "Up to 2 additional media files (image or video).",
    },
  ],
  flags: [
    { name: "--dry-run", description: "Validate and audit locally; no upload." },
    { name: "--json", description: "Print structured JSON to stdout instead of human text." },
    {
      name: "--quiet",
      description:
        "Print just the draft ID to stdout (one line). Short form: `-q`. Re-running with the same poster bytes is idempotent: a second invocation reuses the existing draft (`code:\"draft_reused\"`, `created_new:false`) instead of creating a duplicate.",
    },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse drafts create event.json poster.jpg" },
    { command: "localpulse drafts create event.json poster.jpg --dry-run" },
    { command: "localpulse drafts create event.json poster.jpg --json" },
    { command: "localpulse drafts create event.json poster.jpg --quiet" },
  ],
  auditBlocks: true,
  schemaRef: true,
  auditRef: true,
  mediaTypesRef: true,
  charterRef: true,
  checklist: [
    "description.intro: 1–2 sentences. The hook — names the headliner, the venue space, and one concrete fact (album, year, scene moment).",
    "description.lineup_focus: 1–4 sentences. Who is playing and why this pairing matters tonight (headliner ↔ support).",
    "description.experience_focus: 1–4 sentences. What the night feels like — room character, audience format, time arc (doors → acts → close). No logistics dump (doors/start/end are in event_datetime_ranges; programme detail in lineup_text). No inline separators (·, |, –, —, •, /) — use sentences.",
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
  summary: "View and update a draft's fields in place (audit blocks on `--set` edits)",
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
    {
      name: "--dry-run",
      description:
        "Compute the merged draft locally and print the field diff (`changes[]`) without calling PATCH. Pairs with `--set`; on its own it's a no-op.",
    },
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
      label: "Preview the diff before writing",
      command: 'localpulse drafts edit abc-123 --set title="New Title" --dry-run --json',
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

export const DRAFTS_SCHEMA_COMMAND: Command = {
  id: "drafts.schema",
  parentId: "drafts",
  label: "Show input schema",
  navLabel: "Schema",
  summary:
    "Print the JSON Schema for the event-input payload (the contract `drafts lint` / `drafts create` / `events publish` all parse against)",
  usage: "localpulse drafts schema [--field <path>]",
  flags: [
    {
      name: "--field",
      value: "<path>",
      description:
        "Print the JSON Schema fragment at this dotted-bracket path (e.g. `entities[].links[].type`, `event_datetime_ranges[].start`). Empty bracket `[]` resolves the array's `items` schema. Unknown paths exit non-zero with the nearest valid prefix.",
    },
    {
      name: "--json",
      description:
        "Universal flag; output is always JSON for this command (the schema is the payload).",
    },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse drafts schema" },
    { command: "localpulse drafts schema --field 'embed_urls[]'" },
    { command: "localpulse drafts schema --field 'entities[].links[].type'" },
    { command: "localpulse drafts schema --field 'event_datetime_ranges[].start'" },
    { command: "localpulse drafts schema | jq '.properties.pricing'" },
  ],
  schemaRef: true,
};

export const DRAFTS_LINT_COMMAND: Command = {
  id: "drafts.lint",
  parentId: "drafts",
  label: "Lint draft JSON",
  navLabel: "Lint",
  summary: "Schema validate + run quality audit (always-on liveness probes for music platforms)",
  usage: "localpulse drafts lint <event.json> [--poster <path>]",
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
  summary: "Delete a draft by ID, or a batch matching --status / --older-than",
  usage: "localpulse drafts delete [<draft_id>] [--status <s>] [--older-than <duration>] [--if-exists] [--dry-run]",
  args: [
    {
      name: "draft_id",
      description:
        "UUID of the draft to delete. Mutually exclusive with `--status` / `--older-than` (use one or the other).",
    },
  ],
  flags: [
    {
      name: "--status",
      value: "<uploading|processing|ready|failed>",
      description:
        "Delete every draft matching this status. Drafts are listed via the same server-side filter as `drafts list --status` and deleted one by one.",
    },
    {
      name: "--older-than",
      value: "<duration>",
      description:
        "Restrict the batch to drafts whose `updated_at` is older than the given duration. Examples: `1h`, `24h`, `7d`. Requires `--status`.",
    },
    {
      name: "--if-exists",
      description:
        "Treat 'draft not found' as success (`code:\"draft_already_absent\"`, exit 0). Makes the delete idempotent.",
    },
    {
      name: "--dry-run",
      description:
        "Print the IDs that would be deleted (`would_delete[]`) without calling DELETE. Pairs with `--status` / `--older-than`; on a single ID it just describes that one row.",
    },
    { name: "--json", description: "Output structured JSON." },
    {
      name: "--quiet",
      description:
        "Print one deleted ID per line. Short form: `-q`. JSON wins if both flags are passed.",
    },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse drafts delete 9c55138b-67bd-4e58-bbfe-42fd3624c645" },
    {
      label: "Idempotent delete",
      command: "localpulse drafts delete 9c55138b-67bd-4e58-bbfe-42fd3624c645 --if-exists",
    },
    {
      label: "Preview a batch",
      command: "localpulse drafts delete --status failed --dry-run --json",
    },
    {
      label: "Drop every failed draft older than a day",
      command: "localpulse drafts delete --status failed --older-than 24h",
    },
    {
      command: "localpulse drafts list --quiet | xargs -n1 localpulse drafts delete --if-exists",
    },
  ],
};

export const DRAFTS_PUBLISH_COMMAND: Command = {
  id: "drafts.publish",
  parentId: "drafts",
  label: "Publish draft",
  navLabel: "Publish",
  summary: "Publish an existing draft by ID (audit-blocking; reuses media already on the server)",
  usage: "localpulse drafts publish <draft_id>",
  args: [
    {
      name: "draft_id",
      required: true,
      description: "UUID of the draft to publish.",
    },
  ],
  flags: [
    { name: "--json", description: "Print structured JSON to stdout instead of human text." },
    {
      name: "--quiet",
      description:
        "Print just the published event URL to stdout (one line). Short form: `-q`. JSON wins if both flags are passed.",
    },
    { name: "--help", description: "Show this help." },
  ],
  examples: [
    { command: "localpulse drafts publish 9c55138b-67bd-4e58-bbfe-42fd3624c645" },
    { command: "localpulse drafts publish 9c55138b-67bd-4e58-bbfe-42fd3624c645 --json" },
    { command: "localpulse drafts publish 9c55138b-67bd-4e58-bbfe-42fd3624c645 --quiet" },
    {
      label: "Publish every ready draft",
      command: "localpulse drafts list --status ready --quiet | xargs -n1 localpulse drafts publish",
    },
  ],
  auditBlocks: true,
  auditRef: true,
  charterRef: true,
  checklist: [
    "description.intro: 1–2 sentences. The hook — names the headliner, the venue space, and one concrete fact (album, year, scene moment).",
    "description.lineup_focus: 1–4 sentences. Who is playing and why this pairing matters tonight (headliner ↔ support).",
    "description.experience_focus: 1–4 sentences. What the night feels like — room character, audience format, time arc (doors → acts → close). No logistics dump (doors/start/end are in event_datetime_ranges; programme detail in lineup_text). No inline separators (·, |, –, —, •, /) — use sentences.",
    "entities: only create one when there's a canonical link. Venues, venue rooms, absent actors, dead composers, and redundant band members do NOT get entities.",
    `embed_urls: music events carry exactly ONE ${MUSIC_PROVIDERS_SLASHED} link — the headliner's. Never invent URLs — omit if uncertain.`,
    "ticketing_url: the real buy flow, not the event detail page.",
    "tags: no venue names / rooms / event titles.",
  ],
  flow: [
    "Fetch /api/drafts/{id}                    (read stored event_data)",
    "Run quality audit on event_data — blocks on any finding (parity with `events publish`)",
    "POST /api/drafts/{id}/publish             (PublishService: dedupe + insert + reparent media)",
  ],
};

export const EVENTS_SEARCH_COMMAND: Command = {
  id: "events.search",
  parentId: "events",
  label: "Search",
  navLabel: "Search",
  summary: "Search upcoming events",
  usage: "localpulse events search <query> [options]",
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
    {
      name: "--quiet",
      description:
        "Print one frontend URL per stdout line (no titles, no separators). Short form: `-q`.",
    },
    { name: "--limit", value: "<n>", description: "Results per page (1-25, default 10)" },
    { name: "--cursor", value: "<n>", description: "Pagination offset" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: 'localpulse events search "amsterdam"' },
    { command: 'localpulse events search "techno" --city Amsterdam' },
    { command: 'localpulse events search "festival" --date weekend --tz Europe/Amsterdam' },
    { command: 'localpulse events search "amsterdam" --all' },
    { command: 'localpulse events search "berlin" --json' },
    { command: `localpulse events search "amsterdam" --quiet` },
    { command: `localpulse events search "amsterdam" --json | jq '.results[].frontend_url'` },
  ],
};

export const EVENTS_SHOW_COMMAND: Command = {
  id: "events.show",
  parentId: "events",
  label: "Show",
  navLabel: "Show",
  summary: "View details of a published event (read-only)",
  usage: "localpulse events show <poster_id> [options]",
  args: [
    { name: "poster_id", required: true, description: "Poster UUID of the published event" },
  ],
  flags: [
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { label: "View event details", command: "localpulse events show abc-123" },
    { label: "JSON output for programmatic use", command: "localpulse events show abc-123 --json" },
    {
      label: "Pipe one field with jq",
      command: "localpulse events show abc-123 --json | jq '.event.ticketing_url'",
    },
  ],
  editableFieldsRef: true,
};

export const EVENTS_EDIT_COMMAND: Command = {
  id: "events.edit",
  parentId: "events",
  label: "Edit",
  navLabel: "Edit",
  summary: "Update published event fields (use `events show` to view)",
  usage: "localpulse events edit <poster_id> --set key=value [--set key=value ...]",
  args: [
    { name: "poster_id", required: true, description: "Poster UUID of the published event" },
  ],
  flags: [
    { name: "--set", value: "key=value", description: "Set a field (repeatable for multiple fields). Required — `events edit` without `--set` errors and points at `events show`." },
    {
      name: "--dry-run",
      description:
        "Compute the merged event locally and print the field diff (`changes[]`) without calling PATCH. Requires `--set`.",
    },
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { label: "Update event title", command: 'localpulse events edit abc-123 --set title="Updated Event Name"' },
    {
      label: "Preview the diff before writing",
      command: 'localpulse events edit abc-123 --set title="X" --dry-run --json',
    },
    { label: "Mark as sold out", command: "localpulse events edit abc-123 --set is_sold_out=true" },
    {
      label: "Update multiple fields",
      command: 'localpulse events edit abc-123 --set title="New Name" --set is_cancelled=false',
    },
    { label: "Set tags (JSON array)", command: `localpulse events edit abc-123 --set 'tags=["techno","house"]'` },
    {
      label: "Replace entities (atomic bulk-replace; one search-blob rebuild)",
      command:
        'localpulse events edit abc-123 --set \'entities=[{"name":"Artist","entity_type":"performer","links":[{"type":"spotify","url":"https://open.spotify.com/artist/..."}]}]\'',
    },
    { label: "JSON output for programmatic use", command: 'localpulse events edit abc-123 --set title="X" --json' },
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
    { command: 'localpulse events search "amsterdam"' },
    { command: "localpulse events publish event.json poster.jpg" },
    { command: "localpulse drafts create event.json poster.jpg" },
    { command: "localpulse drafts list" },
    { command: "localpulse drafts schema" },
    { command: "localpulse drafts lint event.json" },
    { command: "localpulse drafts edit <draft_id>" },
    { command: "localpulse drafts publish <draft_id>" },
    { command: "localpulse events show <poster_id>" },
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
  EVENTS_PARENT_COMMAND,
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
  DRAFTS_SCHEMA_COMMAND,
  DRAFTS_LINT_COMMAND,
  DRAFTS_DELETE_COMMAND,
  DRAFTS_PUBLISH_COMMAND,
  EVENTS_PARENT_COMMAND,
  EVENTS_PUBLISH_COMMAND,
  EVENTS_SEARCH_COMMAND,
  EVENTS_SHOW_COMMAND,
  EVENTS_EDIT_COMMAND,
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
