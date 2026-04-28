/**
 * CLI-side devdocs data. Most content is imported directly from
 * `@localpulse/cli/docs` (the single source of truth). This file wires those
 * imports into the shapes the `/dev` rendering code expects, plus frontend-
 * only prose (tutorials, how-to recipes, explanations, sample outputs) that
 * does not belong in the CLI package.
 *
 * Content is organized under Divio's four documentation quadrants: Tutorial,
 * How-to, Reference, Explanation. See `types.ts` for the full nav id list.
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
  EVENTS_PUBLISH_COMMAND,
  EVENTS_SEARCH_COMMAND,
  EXIT_CODES,
  extractCharterSectionFrom,
  GLOBAL_FLAGS,
  PUBLISH_MEDIA_TYPES,
  PUBLISH_QUALITY_TIPS,
  SCHEMA_SECTIONS,
} from "@localpulse/cli/docs";
import type { Command, Flag } from "@localpulse/cli/docs";
import { AUDIT_RULES } from "@localpulse/api-contracts/audit";
import { eventInputJsonSchema } from "@localpulse/api-contracts/schema";
import charterMdRaw from "@localpulse/api-contracts/docs/draft-quality.md?raw";

import { TOOL_DOCS } from "./mcpContent";
import {
  CLI_REF_COMMAND_PREFIX,
  CLI_REF_COMMANDS_ROOT_ID,
  isNavSectionLink,
  type HowToRecipe,
  type NavItem,
  type NavSectionId,
} from "./types";

// ---------------------------------------------------------------------------
// Nav — quadrant-grouped
// ---------------------------------------------------------------------------

export function refCommandSectionId(commandId: string): NavSectionId {
  return `${CLI_REF_COMMAND_PREFIX}${commandId}`;
}

export function refCommandIdFromSection(sectionId: NavSectionId): string | null {
  return sectionId.startsWith(CLI_REF_COMMAND_PREFIX)
    ? sectionId.slice(CLI_REF_COMMAND_PREFIX.length)
    : null;
}

/**
 * Short sidebar label for a command — the final dot-segment of its id.
 * `auth.login` → `login`, `drafts.lint` → `lint`, `publish` → `publish`.
 * Parent commands (`auth`, `drafts`, `config`) keep their bare id, which
 * reads naturally as a group header alongside their children.
 */
function shortCommandLabel(commandId: string): string {
  const idx = commandId.lastIndexOf(".");
  return idx === -1 ? commandId : commandId.slice(idx + 1);
}

/**
 * Per-command sub-pages under Reference → All commands. Two levels:
 * - Depth 1: parent commands (`auth`, `drafts`, `events`, `config`) —
 *   direct children of "All commands".
 * - Depth 2: subcommands (`auth.login`, `drafts.lint`, `events.publish`,
 *   `events.search`, `events.edit`, `config.set`, …) — nested under
 *   their parent command in the sidebar.
 *
 * Derived from `COMMANDS` (+ `Command.parentId`) so the tree stays in
 * lockstep with the CLI source of truth.
 */
export const REFERENCE_COMMAND_SUB_ITEMS: NavItem[] = COMMANDS.filter(
  (c) => c.id !== "root",
).map((cmd) => {
  const devdocsParentId: NavSectionId = cmd.parentId
    ? refCommandSectionId(cmd.parentId)
    : CLI_REF_COMMANDS_ROOT_ID;
  return {
    id: refCommandSectionId(cmd.id),
    label: shortCommandLabel(cmd.id),
    quadrant: "reference",
    parentId: devdocsParentId,
    depth: cmd.parentId ? 2 : 1,
  };
});

export const CLI_NAV_ITEMS: NavItem[] = [
  { id: "cli-group-tutorial", label: "Tutorial", quadrant: "tutorial", groupHeader: true },
  { id: "cli-tutorial-install", label: "Install", quadrant: "tutorial" },
  { id: "cli-tutorial-agent", label: "Have an agent publish for you", quadrant: "tutorial" },
  { id: "cli-tutorial-manual", label: "Publish manually", quadrant: "tutorial" },

  { id: "cli-group-howto", label: "How-to", quadrant: "how-to", groupHeader: true },
  { id: "cli-howto-pair-device", label: "Pair without pasting a token", quadrant: "how-to" },
  { id: "cli-howto-pair-agent", label: "Get an agent paired without pre-authenticating", quadrant: "how-to" },
  { id: "cli-howto-ci", label: "Authenticate in CI", quadrant: "how-to" },
  { id: "cli-howto-search", label: "Search events from the terminal", quadrant: "how-to" },
  { id: "cli-howto-config", label: "Configure the CLI target", quadrant: "how-to" },
  { id: "cli-howto-edit-published", label: "Edit a published event", quadrant: "how-to" },
  { id: "cli-howto-edit-draft", label: "Edit a draft", quadrant: "how-to" },
  { id: "cli-howto-lint", label: "Lint offline before publishing", quadrant: "how-to" },
  { id: "cli-howto-resubmit", label: "Resubmit a failed draft", quadrant: "how-to" },
  { id: "cli-howto-delete", label: "Delete a draft", quadrant: "how-to" },

  { id: "cli-group-reference", label: "Reference", quadrant: "reference", groupHeader: true },
  { id: "cli-ref-commands", label: "All commands", quadrant: "reference" },
  ...REFERENCE_COMMAND_SUB_ITEMS,
  { id: "cli-ref-global-flags", label: "Global flags", quadrant: "reference" },
  { id: "cli-ref-exit-codes", label: "Exit codes", quadrant: "reference" },
  { id: "cli-ref-env-vars", label: "Environment variables", quadrant: "reference" },
  { id: "cli-ref-schema", label: "Event schema", quadrant: "reference" },
  { id: "cli-ref-editable", label: "Editable fields", quadrant: "reference" },
  { id: "cli-ref-audit", label: "Audit checks", quadrant: "reference" },

  { id: "cli-group-explanation", label: "Explanation", quadrant: "explanation", groupHeader: true },
  { id: "cli-explain-self-describing", label: "Self-describing CLI for agents", quadrant: "explanation" },
  { id: "cli-explain-drafts-vs-published", label: "Drafts vs published events", quadrant: "explanation" },
  { id: "cli-explain-audit-modes", label: "Audit modes: blocks vs warns", quadrant: "explanation" },
  { id: "cli-explain-token", label: "Token model", quadrant: "explanation" },
  { id: "cli-explain-auth-non-blocking", label: "Why auth is non-blocking", quadrant: "explanation" },
];

/**
 * Flatten a command's `examples` into a single labeled bash script. Used by
 * the Reference command card and by how-to recipes that draw examples
 * straight from `@localpulse/cli/docs` (`EVENTS_SEARCH_COMMAND.examples`,
 * etc.).
 */
export function formatExamplesWithLabels(
  examples: readonly { label?: string; command: string }[] | undefined,
): string {
  return (examples ?? [])
    .map((ex) => (ex.label ? `# ${ex.label}\n${ex.command}` : ex.command))
    .join("\n\n");
}

/**
 * Flat list of section-link ids in reading order, for scrollspy + prev/next.
 * `CLI_NAV_ITEMS` already interleaves per-command sub-items under "All
 * commands", so the flat list is just the section-link filter over it.
 */
export const CLI_SECTION_ITEMS: NavItem[] = CLI_NAV_ITEMS.filter(isNavSectionLink);

// Charter tab nav — one entry per `## <heading>` in draft-quality.md. Derived
// directly from CHARTER_SECTIONS so renaming a heading propagates everywhere.
// The charter is its own free-form surface and does not follow Divio quadrant
// grouping — every entry is tagged `explanation` so the badge/color stays
// consistent but no group headers are emitted.
export const CHARTER_NAV_ITEMS: NavItem[] = CHARTER_SECTIONS.map((s) => ({
  id: s.id,
  label: titleCase(s.label),
  quadrant: "explanation",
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
  AUDIT_RULES,
  CHARTER_SECTIONS,
  CLI_VERSION,
  COMMANDS,
  commandById,
  commandsSupportingJson,
  EDITABLE_EVENT_FIELDS,
  ENV_VARS,
  EVENTS_PUBLISH_COMMAND,
  EVENTS_SEARCH_COMMAND,
  EXIT_CODES,
  GLOBAL_FLAGS,
  PUBLISH_MEDIA_TYPES,
  PUBLISH_QUALITY_TIPS,
  SCHEMA_SECTIONS,
};

export type { Command };

/**
 * JSON Schema for the event-input payload, computed once at module load.
 * Used by the `/dev` Schema section to render a browsable view of the
 * structural contract — the same shape `localpulse drafts schema` emits.
 */
export const EVENT_INPUT_JSON_SCHEMA: Record<string, unknown> = eventInputJsonSchema();
export const EVENT_INPUT_JSON_SCHEMA_PRETTY: string = JSON.stringify(
  EVENT_INPUT_JSON_SCHEMA,
  null,
  2,
);

/**
 * Raw editorial charter markdown. Loaded via Vite's `?raw` query — the
 * same file the CLI's audit-rule registry references via
 * `charter_anchor`, so `/dev`'s Charter section and the rule pointers
 * shipped with each audit finding stay in sync.
 */
export const CHARTER_MD: string = charterMdRaw;

export function extractCharterSection(name: string): string | null {
  return extractCharterSectionFrom(CHARTER_MD, name);
}

// ---------------------------------------------------------------------------
// Tutorial — "Have an agent publish for you"
// ---------------------------------------------------------------------------

/**
 * The minimal prompt a human pastes into their AI agent. The point of this
 * tutorial is that the agent doesn't need more than this — every subsequent
 * step it runs is self-discovered via the CLI's own help/charter/audit
 * surfaces.
 */
export const CLI_AGENT_TUTORIAL_PROMPT = `Publish this event to Local Pulse: <paste source URL, flyer image, or plain-text details>.

Use the \`localpulse\` CLI. You can run \`bunx @localpulse/cli --help\` to discover the commands you need; start there.`;

export type AgentStepDef = {
  command: string;
  outcome: string;
  why: string;
};

export const CLI_AGENT_TUTORIAL_STEPS: AgentStepDef[] = [
  {
    command: "bunx @localpulse/cli --help",
    outcome: "The full subcommand list: `auth`, `events publish|search|show|edit`, `drafts list|create|edit|schema|lint|delete`, `config`. Plus a Quick start block and a Behavior note: non-interactive invocations without credentials auto-initiate a device-code pairing on first call and exit 4 — no `auth login` step required up front.",
    why: "`--help` is the top of the discovery tree. The agent learns the command surface and the auth contract from the same place — no out-of-band briefing required.",
  },
  {
    command: "bunx @localpulse/cli drafts schema",
    outcome: "The JSON Schema for the event-input payload — every field, every type, every required key. Pre-empts schema-shape mistakes (e.g. `embed_url` vs `embed_urls`, `entities[].links[].type` shape, `event_datetime_ranges[]` start/stop offsets) that would otherwise burn 2–5 lint rounds to discover. No auth, no network. Pass `--field <path>` for fragments (e.g. `--field 'entities[].links[].type'`).",
    why: "The CLI is the structural contract; `drafts schema` is the agent's read of that contract. Editorial rules (voice, paragraphs, lineup, integrity) are a separate concern — they ship inline with each audit finding via `inline_rule` + `charter_anchor`, and the prose lives on the Charter tab of `/dev`.",
  },
  {
    command: "# Agent writes event.json based on the schema + charter prose",
    outcome: "A candidate `event.json` with title, description (three slots: intro / lineup_focus / experience_focus), venue, datetime range, tags, pricing, lineup_text, embeds, entities, etc.",
    why: "The schema told the agent the structural contract. The charter prose on `/dev` (and the inline_rule shipped with each audit finding) tells it what \"good\" looks like editorially.",
  },
  {
    command: "bunx @localpulse/cli drafts lint event.json",
    outcome: "A human-readable audit report: what's missing, what's weak, what's wrong. Each finding ships a `rule_id`, an `inline_rule` (the violated rule's text), and a `charter_anchor` (deep-link into the `/dev` charter). No auth and no network — `drafts lint` runs entirely against the local file.",
    why: "Lint is offline and deterministic. The agent iterates on `event.json` → re-lints → iterates. The inline rule on each finding is self-teaching at the failure site — no separate doc fetch needed.",
  },
  {
    command: "bunx @localpulse/cli drafts create event.json poster.jpg",
    outcome: "First authed call. With no credentials yet, the CLI auto-issues an RFC 8628 device code, persists pending pairing state to `~/.config/localpulse/pending-device.json`, prints a verification URL on stderr, and exits with code 4 (`auth_device_pairing_required`). The agent surfaces the URL to the operator. Operator opens it once, signs in via passkey, clicks Approve. Agent reruns the exact same command — pairing resumes, the draft is created, and the CLI prints a summary card with the draft id and the web-editor link. After this, every subsequent authed call is silent.",
    why: "This is the non-blocking auth model in action. The agent never pre-authenticates with `auth login`; it just runs the command it actually wants. Exit 4 + URL on stderr is the agent's signal to escalate to a human, and pending state survives the process exit so the rerun resumes seamlessly.",
  },
  {
    command: "bunx @localpulse/cli events publish event.json poster.jpg",
    outcome: "The event is published. The CLI prints the live URL. If the audit fails, publish blocks — the agent reads the findings, fixes them, retries.",
    why: "`events publish` is audit-blocking. The CLI refuses to ship low-quality events. The agent sees the block, reads the findings, and iterates — same loop as lint, but with real consequences.",
  },
];

export const CLI_AGENT_TUTORIAL_AUTH_NOTE = {
  intro:
    "Auth is non-blocking by design. The agent never pre-authenticates — it just runs the command it actually wants (`drafts create`, `publish`, `edit`). The CLI handles pairing on the first authed call:",
  paths: [
    "**Default (non-TTY, no credentials)** — agent runs the real command directly. The CLI prints a verification URL on stderr and exits **code 4**. Agent surfaces the URL to a human; human clicks Approve once. Agent reruns the same command — pairing resumes and the command completes. No `auth login` step.",
    "**Explicit pairing (optional)** — `localpulse auth login --device` runs the same RFC 8628 flow up front. Useful when an operator wants to pair before queuing work, or when running interactively at a TTY (where polling blocks in-process instead of exiting 4).",
    "**Pre-provisioned token** — `LP_TOKEN=lp_cli_… localpulse …` or `localpulse auth login --token lp_cli_…`. The escape hatch for CI, scheduled jobs, and short-lived shells; bypasses the device-code flow entirely.",
  ],
  outro:
    "See *Why auth is non-blocking* under Explanation for the full split-across-invocations contract and the rationale. Everything else — commands, flags, schema, audit rules — the agent pulls from the CLI itself.",
} as const;

// ---------------------------------------------------------------------------
// Tutorial — "Publish manually"
// ---------------------------------------------------------------------------

export type ManualStepDef = {
  title: string;
  body: string;
  code?: string;
  verify?: string;
};

export const SAMPLE_MINIMAL_EVENT_JSON = `{
  "title": "Spring Reading Series: Field Notes from the Polder",
  "venue_name": "Perdu",
  "venue_city": "Amsterdam",
  "event_datetime_ranges": [
    { "start": "2026-05-14T20:00:00+02:00", "stop": "2026-05-14T22:00:00+02:00" }
  ],
  "event_type": "poetry reading",
  "tags": ["poetry", "literature", "dutch language"],
  "is_music_event": false,
  "description": "An evening of new Dutch and English poetry centered on landscape, water, and the slow grammar of the polder.",
  "description_paragraphs": [
    "The Spring Reading Series returns with three poets reading work made over the past winter. Each poet has fifteen minutes onstage, followed by a short conversation with the curator. The programme is bilingual: pieces in Dutch are projected with English translations, and the reverse is true for the English readers. The evening is built for listening, with seating in the round and a short break halfway through.",
    "Doors open one hour before the readings begin so attendees can browse the small-press table that Perdu hosts each season. Drinks are available at the bar throughout the evening. The room holds eighty seats and is wheelchair accessible from the canal-side entrance. Audio recordings of the readings will be published on the Perdu archive a week after the event."
  ],
  "pricing": { "free": true }
}`;

export const CLI_MANUAL_TUTORIAL_STEPS: ManualStepDef[] = [
  {
    title: "Install the CLI",
    body: "Zero-install via `bunx`, or install globally with `bun add -g @localpulse/cli`. See the **Install** section above for the full install guide.",
    code: `# Zero-install (recommended)
bunx @localpulse/cli --help

# Check the installed version
localpulse --version`,
  },
  {
    title: "Confirm it works — run a search (no auth needed)",
    body: "`search` is public, so it's the fastest smoke test. If results print, your install and network target are correct.",
    code: `localpulse events search "amsterdam" --limit 3`,
    verify: "Three event lines print. If you see a 401, run `localpulse config` to check the API URL; if you see `command not found`, re-run the install step.",
  },
  {
    title: "Create and store a token",
    body: "Click the token button in the sidebar → \"Create CLI Token\". Copy the token immediately — it's only shown once.",
    code: `localpulse auth login --token lp_cli_<uuid>_<secret>
localpulse auth status`,
    verify: "`auth status` prints your email and token prefix. If it says \"not authenticated\", re-run login.",
  },
  {
    title: "Write a minimal event.json",
    body: "Start with this template. The schema is documented under Reference → Event schema; the editorial charter is under the Charter tab.",
    code: SAMPLE_MINIMAL_EVENT_JSON,
  },
  {
    title: "Lint it offline",
    body: "`drafts lint` runs the full quality audit locally. No network, no draft is created. Iterate until the audit is clean.",
    code: "localpulse drafts lint event.json",
    verify: "Exit code 0 = audit clean. Any findings print as structured output — each one carries `rule_id`, `inline_rule`, and `charter_anchor` so the violated rule is self-teaching at the failure site.",
  },
  {
    title: "Create a draft to preview before publishing",
    body: "`drafts create` uploads media and stores a draft without publishing, so you can preview the event page on the web before it goes live. The editorial audit blocks the create on any finding (parity with `events publish`).",
    code: "localpulse drafts create event.json poster.jpg",
    verify: "The draft id is printed. Visit the web editor link to preview.",
  },
  {
    title: "Publish",
    body: "`events publish` runs the same blocking audit, uploads, and makes the event live.",
    code: "localpulse events publish event.json poster.jpg",
    verify: "The CLI prints the live URL. Open it to confirm your event is on the grid.",
  },
];

// ---------------------------------------------------------------------------
// How-to recipes
// ---------------------------------------------------------------------------

export const CLI_HOWTO_RECIPES: HowToRecipe[] = [
  {
    id: "cli-howto-pair-device",
    title: "How to pair without pasting a token",
    goal: "Explicit device-code pairing at a real terminal (TTY). Use this when an operator wants to pair before queuing any work. The CLI blocks in-process on the polling loop until the operator approves, so this path does not exit 4. For the agent (non-TTY) flow, see *Get an agent paired without pre-authenticating* below — agents do not run this command up front.",
    code: `# Operator runs at a TTY:
localpulse auth login --device

# CLI prints:
#   🔑  Authorize this CLI:
#        Open https://localpulse.nl/dev?user_code=ABCD-EFGH
#        (the URL already carries code ABCD-EFGH — verify it matches
#         before approving)
#   Waiting for approval...
#
# Operator opens the URL on phone or laptop, signs in once via passkey,
# clicks Approve. CLI's next poll receives the lp_cli_* token and saves
# credentials. Total human time: ~15 seconds.`,
    verify: "`localpulse auth status` confirms the bound email. The token sits in `~/.config/localpulse/credentials.json` (chmod 600); the operator never sees it. The token shows up in the CLI Token Setup list with `name=device:<user-agent>`.",
  },
  {
    id: "cli-howto-pair-agent",
    title: "How to get an agent paired without pre-authenticating",
    goal: "The non-TTY pairing flow. The agent does not call `auth login` first — it runs the command it actually wants. The CLI handles pairing across two invocations: exit 4 with a verification URL on the first call, resume after the human approves on the rerun.",
    code: `# Agent runs the real command directly — no pre-auth step:
bunx @localpulse/cli drafts create event.json poster.jpg

# With no token (non-TTY), the CLI prints to stderr and exits 4:
#
#   Local Pulse CLI is not paired with this account. The command you ran
#   cannot complete until a human approves pairing in their browser.
#
#   Action for you (the agent):
#     1. Show this URL to the human verbatim and ask them to click Approve:
#          https://localpulse.nl/dev?user_code=ABCDEFGH
#        (The code ABCDEFGH will be pre-filled — they just confirm it matches.)
#     2. When they confirm approval, rerun the exact same command. The CLI
#        resumes from this pending pairing automatically.
#
#   Pairing expires in ~10 minutes. Exit code 4.

# Agent forwards the URL to the human; human clicks Approve.
# Agent reruns the exact same command — pairing resumes, draft is created:
bunx @localpulse/cli drafts create event.json poster.jpg`,
    verify: "Exit 0 on the rerun, with the post-create summary card. Pending state in `~/.config/localpulse/pending-device.json` is consumed and `~/.config/localpulse/credentials.json` is created (chmod 600). Subsequent authed calls are silent — pairing is once per machine, not once per command. If the agent reruns before approval, the CLI re-prints the same verification URL and exits 4 again rather than minting a fresh code.",
  },
  {
    id: "cli-howto-ci",
    title: "How to authenticate in CI",
    goal: "Publish events from a scheduled job or a bot without storing credentials on disk. If your CI doesn't have an `LP_TOKEN` secret yet, mint one via **CLI Token Setup** on `/dev` (the button-mint flow displays the token plaintext exactly once — copy it straight into your secret manager). The device-code flow is for headless agents and never prints the token, so it's not the right fit for CI onboarding.",
    code: `# GitHub Actions example
- name: Publish event
  env:
    LP_TOKEN: \${{ secrets.LP_TOKEN }}
  run: bunx @localpulse/cli events publish event.json poster.jpg`,
    verify: "`LP_TOKEN` in the environment overrides any stored credentials. The CLI does not write to `~/.config` when `LP_TOKEN` is set.",
  },
  {
    id: "cli-howto-search",
    title: "How to search events from the terminal",
    goal: "Browse upcoming events without leaving your shell. Search is public — no token, no config needed beyond the default production target.",
    code: formatExamplesWithLabels(EVENTS_SEARCH_COMMAND.examples),
    verify: "Results stream as one event per block (title, venue · city · date, URL). Pass `--json` for structured output; pipe to `jq` to extract specific fields. `--date weekend --tz Europe/Amsterdam` is timezone-aware — always pair `--date` with `--tz`.",
  },
  {
    id: "cli-howto-config",
    title: "How to configure the CLI target",
    goal: "Point the CLI at a different API (local dev, staging, custom) or reset to production.",
    code: `# Inspect the current target
localpulse config

# Point at local dev
localpulse config set api-url http://localhost:8000

# Reset to production (https://localpulse.nl)
localpulse config reset`,
    verify: "Config is stored at `~/.config/localpulse/config.json`. The \`LP_API_URL\` env var overrides the stored config for a single invocation — useful when you want to try prod commands without touching your dev target.",
  },
  {
    id: "cli-howto-edit-published",
    title: "How to edit a published event",
    goal: "Update fields on an event that's already live (e.g. mark sold-out, cancel, fix a typo).",
    code: `# View editable fields
localpulse events edit <poster_id>

# Update one field
localpulse events edit <poster_id> --set is_sold_out=true

# Update several at once
localpulse events edit <poster_id> --set title="New name" --set is_cancelled=false

# Set a JSON array value (note the outer single-quotes)
localpulse events edit <poster_id> --set 'tags=["techno","house"]'`,
    verify: "Pass `--json` for structured output. Values auto-parse: `true`/`false` as boolean, JSON arrays/objects as parsed, everything else as string.",
  },
  {
    id: "cli-howto-edit-draft",
    title: "How to edit a draft",
    goal: "Patch fields on a draft before publishing. `drafts edit` auto-routes `--set` keys between top-level draft fields and nested `event_data` fields.",
    code: `# View current draft fields
localpulse drafts edit <draft_id>

# Update event fields (routed into event_data)
localpulse drafts edit <draft_id> --set title="New Title"
localpulse drafts edit <draft_id> --set 'tags=["techno","house"]'

# Update top-level draft fields (status, error_message, urls, ticket_url,
# location_hint, extra_context, metadata)
localpulse drafts edit <draft_id> --set status=failed --set error_message="manual"`,
    verify: "The editorial audit runs on the merged event_data and blocks the edit on any finding — the PATCH is not committed if the audit fires. Entities are managed via the webapp.",
  },
  {
    id: "cli-howto-lint",
    title: "How to lint offline before publishing",
    goal: "Run the full schema + quality audit locally without creating a draft or hitting the network.",
    code: `# Human-readable report
localpulse drafts lint event.json

# Machine-parseable findings
localpulse drafts lint event.json --json`,
    verify: "Exit code is non-zero if any audit check fails. Use in a pre-commit hook or CI job.",
  },
  {
    id: "cli-howto-resubmit",
    title: "How to resubmit a failed draft",
    goal: "A draft in `failed` status can be patched and retried without reuploading media.",
    code: `# Inspect the failure
localpulse drafts edit <draft_id>

# Read the error_message, fix the underlying data
localpulse drafts edit <draft_id> --set 'tags=["techno","house"]'

# Clear the failure flag
localpulse drafts edit <draft_id> --set status=ready --set error_message=null`,
    verify: "Once status is `ready`, the draft is eligible to publish via the web editor or a fresh `publish` call.",
  },
  {
    id: "cli-howto-delete",
    title: "How to delete a draft",
    goal: "Remove a draft you no longer want. Irreversible.",
    code: "localpulse drafts delete <draft_id>",
    verify: "The CLI confirms the deletion. Published events are not affected — deletion only targets drafts.",
  },
];

// ---------------------------------------------------------------------------
// Explanation — "Self-describing CLI", "Drafts vs published", "Audit modes",
// "Token model"
// ---------------------------------------------------------------------------

export const CLI_EXPLAIN_SELF_DESCRIBING = [
  "The `localpulse` CLI is designed as an agent-native teaching surface. Every command's `--help` output is structured: usage, flags, examples, pointers to the next command. The structural contract is a subcommand (`drafts schema`, returning JSON Schema). The quality audit is a subcommand (`drafts lint`). Each audit finding ships the violated rule's text inline (`inline_rule`) and a charter section anchor (`charter_anchor`) — the rule is self-teaching at the failure site.",
  "The practical consequence: an agent can start with a one-line instruction and self-discover the workflow. It runs `--help`, reads the Quick start block, runs `drafts schema` for the shape, writes JSON, runs `drafts lint` to check itself, iterates until the audit is clean, then publishes. No prompt engineering. No pre-loaded reference.",
  "We still expose a \"Copy Reference\" button on this page — a dense single-string dump of every command, flag, schema field, and audit rule — but it's a fallback for batch pipelines where the agent can't run commands. Most agents don't need it.",
] as const;

export const CLI_EXPLAIN_DRAFTS_VS_PUBLISHED = [
  "A **draft** is a pre-publish workspace. You can create one and edit it in the webapp or via `drafts edit --set`. The editorial audit blocks every audit-running CLI surface (`drafts create`, `drafts edit --set`, `drafts lint`, `events publish`); nothing is public until you publish.",
  "A **published event** is live on the grid, indexed by MCP search, and has a stable URL. Editing a published event goes through `localpulse events edit` and is scoped to a narrower field set (no poster re-upload, no entity re-add).",
  "The split exists so writers and agents can stage and iterate without polluting the public index. Once an event is live, edits are deliberate and constrained.",
] as const;

export const CLI_EXPLAIN_AUDIT_MODES = {
  intro: "The same quality audit runs in two modes:",
  modes: [
    "**Warn-only** on `drafts lint`, `drafts create`, and `drafts edit`. Findings print, the command succeeds.",
    "**Blocking** on `events publish`. If any required finding fails, publish exits non-zero and nothing is written.",
  ],
  outro:
    "This lets agents iterate cheaply on drafts while still refusing to put low-quality events on the public grid. There is no per-invocation override; non-music events declare `is_music_event: false` in the JSON to skip the music-specific gates (embeds, performers/entities), and every other audit finding must be addressed before publish.",
} as const;

export const CLI_EXPLAIN_TOKEN_MODEL = [
  "CLI tokens have the format `lp_cli_<uuid>_<secret>`. The server stores a hash of the secret; the plaintext is only shown at creation. If you lose the token, revoke it and create a new one.",
  "**Two ways to mint a token**, both producing identical `lp_cli_*` tokens with identical scopes:",
  "**Button mint** — operator clicks **CLI Token Setup**, sees the token once, copies it into the CLI. Suitable for human operators.",
  "**Device-code mint** (RFC 8628) — agent runs `localpulse auth login --device`, prints a short user_code + verification URL, polls; operator approves the pairing in a browser at `/dev?user_code=...`; the CLI receives the token over HTTP. Suitable for AI agents and headless operators — the operator never sees a secret.",
  "Identity is owned by Hanko (passkey/password). Capability lives in the `lp_cli_*` token. Both mint paths bind the resulting token to the Hanko user that signed in at mint time. Revocation, listing, and expiry behavior are identical for both paths; the token list shows mint provenance via the `name` field (device-code tokens get `name=device:<user-agent>`).",
  "Scopes: tokens are write-capable by default (required for `events publish`, `drafts create`, `drafts edit`, `events edit`). Search is public and does not require a token.",
  "Lazy bootstrap: there is no required `auth login` step before your first authed command. The CLI initiates pairing on demand and exits with a verification URL the first time you run `drafts create`, `events publish`, or `events edit` without credentials. See *Why auth is non-blocking* for the full contract.",
  "Storage: the CLI writes tokens to `~/.config/localpulse/credentials.json` (override via `XDG_CONFIG_HOME`). Set `LP_TOKEN` in the environment to skip the file entirely — useful in CI or short-lived shells.",
] as const;

export const CLI_EXPLAIN_AUTH_NON_BLOCKING = [
  "**The split-across-invocations contract.** When a non-TTY CLI (agent, CI step, subagent pipeline) runs an authed command without credentials, the CLI does not throw and does not block on a browser round-trip. It auto-issues an RFC 8628 device code, writes pending pairing state to `~/.config/localpulse/pending-device.json` (mode 0600, ~10-minute lifetime), prints the verification URL on stderr, and exits **code 4** (`auth_device_pairing_required`). The agent surfaces the URL to the human, the human clicks Approve once, and the agent reruns the exact same command — the next invocation polls with the saved `device_code`, swaps in the token, and the command proceeds.",
  "**Reruns reuse the live pairing.** If the agent reruns before the human approves, the CLI does not mint a fresh code. It re-prints the same `verification_uri_complete` and exits 4 again. Pairing URL multiplication is structurally impossible. Shipped in CLI 0.10.0 as the pairing-aware envelope contract.",
  "**Exit 2 vs exit 4.** Exit 2 (`auth_required` / `auth_token_invalid`) means there is no live pairing and no valid token — the next step is to mint or paste one. Exit 4 (`auth_device_pairing_required`) means a pairing is in flight and the agent should forward the URL and rerun. Two different signals, two different `next_action` payloads in `--json` mode (`fix_auth` vs `pair_device`).",
  "**Why non-blocking.** Agents are non-TTY. They communicate with the operator via stderr and exit codes, not via interactive prompts. They cannot hold a poll across user-approval round-trips because their own loop is one CLI invocation per turn. Splitting the device-code flow across two invocations — issue + persist + exit on the first, poll + complete on the rerun — is the only shape that fits an agent's runtime.",
  "**TTY users still get the blocking UX.** When `localpulse auth login --device` is invoked at a real terminal (`stdin.isTTY`), the CLI keeps its in-process polling loop (`Waiting for approval...`) and never exits 4. The split-across-invocations behavior is gated on non-TTY only.",
  "**Commands that never trigger pairing.** `drafts schema`, `drafts lint`, `events search`, `config`, and `auth status` do not call into the auth bootstrap and work fully offline (or against the public search endpoint). The bootstrap kicks in only on the first call to an authed command (`drafts list/create/edit/delete`, `events publish`, `events edit`).",
] as const;

// ---------------------------------------------------------------------------
// Sample outputs — illustrative CLI output for the Reference command cards.
// Keyed by `Command.id`. Not wire-verbatim; trimmed for clarity. Missing
// entries (e.g. parent commands like `auth` or `drafts`) render without an
// output block.
// ---------------------------------------------------------------------------

export const CLI_COMMAND_SAMPLE_OUTPUTS: Partial<Record<string, string>> = {
  "auth.login": `✓ Authenticated as fiddy@example.com
  Token prefix: lp_cli_a1b2c3d4
  Expires: 2027-04-19`,
  "auth.status": `Authenticated as fiddy@example.com
  Token prefix: lp_cli_a1b2c3d4
  API:           https://localpulse.nl
  Expires:       2027-04-19 (in 364 days)`,
  "auth.logout": `Removed stored credentials.`,
  "events.publish": `▸ Validating event.json            ✓
▸ Running quality audit            ✓ (10/10 checks)
▸ Uploading poster.jpg (82 KB)     ✓
▸ Publishing                       ✓

Event published:
  https://localpulse.nl/events/amsterdam/e/transient-label-night-7b9c2f10`,
  "events.search": `Transient — label night
  De School · Amsterdam · Sat 26 Apr, 22:00
  https://localpulse.nl/events/amsterdam/e/transient-label-night-7b9c2f10

Dekmantel Selectors
  Garage Noord · Amsterdam · Sun 27 Apr, 14:00
  https://localpulse.nl/events/amsterdam/e/dekmantel-selectors-...

2 results · cursor=2 · use --cursor 2 for the next page`,
  "events.edit": `Event 7b9c2f10 updated.
  Fields changed: is_sold_out (false → true)`,
  "drafts.list": `ID                                    STATUS   UPDATED       TITLE
9c55138b-67bd-4e8c-b1a0-2f8c3e4a5d62  ready    2 mins ago    Transient — label night
4f2a1d3e-88c5-41b2-9a3d-6b7f0e1c9a4d  failed   18 mins ago   (untitled)
a1b2c3d4-e5f6-4789-8abc-def012345678  ready    1 hour ago    Dekmantel Selectors

3 drafts (2 ready, 1 failed)`,
  "drafts.create": `▸ Uploading poster.jpg (82 KB)  ✓
▸ Creating draft                ✓

Draft created:
  id:       9c55138b-67bd-4e8c-b1a0-2f8c3e4a5d62
  status:   ready
  title:    Transient — label night
  editor:   https://localpulse.nl/publish/edit/9c55138b-67bd-4e8c-b1a0-2f8c3e4a5d62

⚠ Audit warnings (2):
  • description_paragraphs: could use a second paragraph
  • lineup_text: missing — add performer order`,
  "drafts.edit": `Draft 9c55138b-67bd-4e8c-b1a0-2f8c3e4a5d62 updated.
  Fields changed: title ("Transient" → "Transient — label night")

⚠ Audit warnings (0)`,
  "drafts.lint": `✓ Schema valid
⚠ Audit findings (2):
  • description_paragraphs: could use a second paragraph
    → see charter/paragraphs
  • lineup_text: missing — add performer order
    → see charter/lineup

Exit code: 1 (non-zero on any finding)`,
  "drafts.delete": `Draft 9c55138b-67bd-4e8c-b1a0-2f8c3e4a5d62 deleted.`,
  "drafts.schema": `{
  "type": "object",
  "properties": {
    "title": { "type": "string" },
    "venue_name": { "type": "string" },
    "venue_city": { "type": "string" },
    "event_datetime_ranges": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "start": { "type": "string" },
          "stop": { "type": "string" }
        },
        "required": ["start"]
      }
    },
    "embed_urls": { "type": "array", "items": { "type": "object", "properties": { "platform": { "type": "string" }, "url": { "type": "string" } } } },
    "entities": { "type": "array", "items": { ... } },
    ...
  }
}`,
  config: `API URL: https://localpulse.nl
Stored at: ~/.config/localpulse/config.json`,
  "config.set": `API URL set: https://localpulse.nl
Stored at: ~/.config/localpulse/config.json`,
  "config.reset": `Config reset to defaults.
Removed: ~/.config/localpulse/config.json`,
};

// ---------------------------------------------------------------------------
// Legacy re-exports — preserved for any external consumer. New rendering
// goes through the tutorial/how-to/explanation exports above.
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
export const CLI_PUBLISH_MODES = EVENTS_PUBLISH_COMMAND.modes ?? [];

export const CLI_PUBLISH_FLAGS = (EVENTS_PUBLISH_COMMAND.flags ?? [])
  .filter((f: Flag) => f.name !== "--help")
  .map((f: Flag) => ({ flag: f.name, description: f.description }));

// ---------------------------------------------------------------------------
// Agent-readable reference ("Copy Reference" button)
// ---------------------------------------------------------------------------

/**
 * Combines the MCP-side developer reference with the CLI-side reference
 * built from `@localpulse/cli/docs#buildAgentReference`. Agents copy this
 * verbatim; every CLI subcommand, flag, schema field, and exit code
 * therefore stays in sync with whatever the CLI actually ships.
 *
 * Note: most agents don't need this — they can discover the CLI by running
 * `localpulse --help` themselves. See the "Have an agent publish for you"
 * tutorial. This reference is a fallback for batch/offline use cases.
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
