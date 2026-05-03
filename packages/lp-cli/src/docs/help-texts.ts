/**
 * Verbatim `localpulse <cmd> --help` output, keyed by Command.id.
 * Isolated in its own module so the frontend (which imports `COMMANDS` for
 * structured fields only) can tree-shake the ~15kB of help strings out of
 * the `/dev` bundle. `render-help.ts` is the single reader on the CLI side.
 */
import { describeProvidersSlashed } from "@localpulse/api-contracts";

const MUSIC_PROVIDERS_SLASHED = describeProvidersSlashed(
  (p) => p.category === "music",
);

export const HELP_TEXTS: Record<string, string> = {
  root: `Usage: localpulse <command> [options]

Commands:
  auth            Login and logout
  drafts list     List your submission drafts
  drafts create   Create a draft without publishing
  drafts edit     View or patch a draft's fields in place
  drafts schema   Print the JSON Schema for the event-input payload
  drafts lint     Schema + quality audit on a local JSON (no network)
  drafts delete   Delete a draft (single ID, or batch by --status / --older-than)
  drafts publish  Publish an existing draft by ID (audit-blocking)
  events publish  Publish an event from event.json + poster (audit-blocking; run \`drafts lint\` first)
  events search   Search upcoming events
  events show     View details of a published event (read-only)
  events edit     Update published event fields (requires \`--set\`)
  config          View and change CLI configuration

Options:
  --help     Show help
  --version  Show version
  --json     Output structured JSON (supported by all commands)
  --quiet    One bare value per stdout line (IDs / URLs) for piping;
             short form -q. JSON wins if both --json and --quiet are passed.

Environment:
  LP_TOKEN    Override stored auth token
  LP_API_URL  Override API base URL (highest priority)

Behavior:
  Non-interactive invocations without credentials auto-initiate a
  device-code pairing and exit 4; forward the printed URL to a human,
  wait for approval, rerun. Interactive terminals get the existing
  blocking pairing prompt. See \`localpulse auth --help\`.

Idempotency:
  - \`drafts create\` is idempotent on the primary poster bytes: a
    second invocation with the same poster reuses the existing draft
    (\`code: "draft_reused"\`, \`created_new: false\`, exit 0).
  - \`drafts delete --if-exists\` makes delete idempotent: a missing
    ID returns \`code: "draft_already_absent"\`, exit 0.
  - \`events publish\` uses event-metadata dedupe: a duplicate exits 5
    with the canonical URL — do not retry, use the returned URL.

Exit codes:
  0  success
  1  validation / usage / general error
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required — non-TTY, no credentials; rerun after approval
  5  duplicate event — publish found an existing match; do not retry
  6  resource not found — draft ID unknown; ask the human to verify

In --json mode every stdout payload is either a success
({ status: "success", code: <command-specific>, ...payload }) or a
failure ({ status: "failure", code, message, next_action: {action, ...},
exit_code, ...ctx }). Failure \`code\` values the CLI emits:
schema_invalid, audit_blocking, duplicate_already_published,
draft_not_found, not_found, auth_required, auth_token_invalid,
auth_device_pairing_required, auth_device_pairing_failed,
server_error_5xx, validation_error_422, rate_limited_429,
network_unreachable, usage_error, api_error_other. Agents MUST branch
on \`status === "failure"\` first, then read \`code\` for the class,
then dispatch on \`next_action.action\` for the next step (fix_input,
fix_auth, fix_audit, fix_poster, skip, retry, pair_device, ask_human,
fix_file). No single-field heuristic is safe.

Quick start:
  localpulse auth login --token <token>
  localpulse events search "amsterdam"
  localpulse events publish event.json poster.jpg
  localpulse drafts create event.json poster.jpg
  localpulse drafts list
  localpulse drafts schema
  localpulse drafts lint event.json
  localpulse drafts edit <draft_id>
  localpulse drafts publish <draft_id>
  localpulse events show <poster_id>

Local dev:
  localpulse config set api-url http://localhost:8000
  localpulse events search "amsterdam"
  localpulse config reset
`,
  auth: `Usage: localpulse auth <command>

Commands:
  login    Authenticate with a Local Pulse CLI token
  logout   Remove stored credentials
  status   Check authentication status and verify token

Non-interactive invocations (pipes, subagents, CI): any authed command
auto-initiates a device-code pairing on first call if no credentials are
found. The CLI prints the verification URL on stderr and exits with
code 4. Forward the URL to a human for approval, then rerun the exact
same command — the CLI resumes from the pending pairing automatically.
No explicit \`auth login\` step is required on this path. If you rerun
before the human approves, the CLI re-prints the same verification URL
and exits 4 again — it does not mint a fresh code.

Exit codes:
  0  authenticated (status) or action completed (login / logout)
  1  usage / validation error
  2  authentication error (no token, bad token, 401/403)
  4  pairing required (non-TTY, no credentials)

Examples:
  localpulse auth login --token lp_cli_...
  localpulse auth status
  localpulse auth status --json
  localpulse auth logout
`,
  "auth.login": `Usage: localpulse auth login [--token <token> | --device]

Options:
  --token <token>        Local Pulse CLI token
  --device               Pair via RFC 8628 device-code flow (browser approval; no token paste)
  --api-url <url>        Override API base URL
  --json                 Output structured JSON
  --help                 Show this help

Two pairing paths:

  1. Token paste (--token / LP_TOKEN / interactive prompt) — operator
     creates a token at https://localpulse.nl/dev, pastes it.
  2. Device-code (--device, recommended for agents) — CLI prints a short
     code + URL, operator opens the URL once, signs in, clicks Approve.
     The token is delivered straight to the CLI; the operator never sees
     it. Implements OAuth 2.0 Device Authorization Grant (RFC 8628).

Exit codes:
  0  authenticated and credentials stored
  1  bad token format or verification error
  2  token rejected by the backend (401/403)

Examples:
  localpulse auth login --token lp_cli_...
  localpulse auth login --token lp_cli_... --json
  LP_TOKEN=lp_cli_... localpulse auth login
  localpulse auth login --device
`,
  drafts: `Usage: localpulse drafts <list|create|edit|schema|lint|delete|publish> [options]

Subcommands:
  list     List your event submission drafts
  create   Create a draft without publishing
  edit     View or patch a draft's fields in place
  schema   Print the JSON Schema for the event-input payload (use --field for fragments)
  lint     Schema validate + quality audit on a local JSON (no network)
  delete   Delete a draft (single ID, or batch by --status / --older-than)
  publish  Publish an existing draft by ID (audit-blocking; reuses media already on the server)

Run \`localpulse drafts <subcommand> --help\` for subcommand details.

Iteration loop:
  1. Write event.json.
  2. \`localpulse drafts lint event.json\` — fix until clean.
  3. \`localpulse drafts create event.json poster.jpg\` — read the
     post-create summary card; refine via the web editor or
     \`localpulse drafts edit <draft_id> --set ...\`.
  4. \`localpulse drafts publish <draft_id>\` — when ready, ship it.

Exit codes:
  0  success
  1  validation / schema / usage error
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)
  5  duplicate event — publish found an existing match; do not retry
  6  draft not found — edit / delete / lint / publish targeted a missing ID

Examples:
  localpulse drafts list
  localpulse drafts list --status failed
  localpulse drafts list --quiet
  localpulse drafts schema
  localpulse drafts schema --field 'entities[].links[].type'
  localpulse drafts lint event.json
  localpulse drafts create event.json poster.jpg
  localpulse drafts edit abc-123 --set title="New Title"
  localpulse drafts publish abc-123
  localpulse drafts delete abc-123
  localpulse drafts delete --status failed --dry-run
`,
  "drafts.list": `Usage: localpulse drafts list [options]

List your event submission drafts and their status.

Options:
  --status <uploading|processing|ready|failed>  Filter by status
  --json                Output structured JSON
  --quiet               One draft ID per stdout line (no status, no URL).
                        Short form -q. Pipes cleanly into
                        \`xargs -n1 localpulse drafts delete\`.
  --help                Show this help

Exit codes:
  0  success
  1  usage error (bad --status value)
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)

Examples:
  localpulse drafts list
  localpulse drafts list --status failed
  localpulse drafts list --quiet
  localpulse drafts list --status failed --quiet
  localpulse drafts list --json
  localpulse drafts list --json | jq '.counts'
`,
  "drafts.create": `Usage: localpulse drafts create <event.json> <poster.jpg> [extra1] [extra2]

Create an event draft without publishing. The draft is uploaded and set to
"ready" status. You can review and publish it later via the web editor.

A quality audit runs and BLOCKS draft creation on any finding (parity
with \`events publish\`). The only declarative escape is
\`is_music_event: false\` in the event JSON (suppresses the
music-specific gates on non-music events). No override flags exist
for editorial findings — fix what the audit names.

Idempotency:
  Drafts are deduplicated server-side by (user, primary_poster_sha256).
  A second invocation with the same primary poster bytes returns the
  existing draft (\`code: "draft_reused"\`, \`created_new: false\`,
  exit 0) — agents can retry safely without spawning duplicates.

Arguments:
  event.json    Path to a JSON file matching the EventDraftData schema (or "-" for stdin).
  poster.jpg    Primary poster image. JPEG / PNG / WebP / MP4 (video).
                Must be ≥20 KB, ≥600×600 px, aspect ≤4:1; known-placeholder
                hashes and intra-session reuse hard-block the draft.
                See the poster-media section of the editorial charter on
                the \`/dev\` devdocs page.
  extra1..2     Up to 2 additional media files (image or video).

Options:
  --dry-run                               Validate and audit locally; no upload.
  --json                                  Print structured JSON to stdout
                                          instead of human text.
  --quiet                                 Print just the draft ID to stdout.
                                          Short form -q.
  --help                                  Show this help.

Quality checklist (audit findings carry the violated rule's text inline plus a charter anchor; the full prose lives on the \`/dev\` devdocs page):
  - description.intro: 1–2 sentences, ≥60 chars, ≥10 words. The hook.
    Names the headliner, the venue space, and one concrete fact. No
    title echo.
  - description.lineup_focus: 1–4 sentences. Who is playing and why this
    pairing matters tonight (headliner ↔ support).
  - description.experience_focus: 1–4 sentences. What the night feels
    like — room character, audience format, time arc. No logistics
    (doors/start/end) — those live in lineup_text. No inline separators
    (·, |, –, —, •, /) — use sentences.
  - entities: only create one when there's a canonical link. Venues,
    venue rooms, absent actors, dead composers, and redundant band
    members do NOT get entities.
  - embed_urls: music events carry exactly ONE ${MUSIC_PROVIDERS_SLASHED}
    link — the headliner's. Never invent URLs — omit if uncertain.
  - ticketing_url: the real buy flow, not the event detail page.
  - tags: ≥3 tags; at least one is neither venue_city nor event_type. No
    venue names / rooms / event titles. No "TBA" / "Coming soon" placeholders.

Iteration tip: run \`localpulse drafts lint event.json\` offline until
the audit is clean before calling \`drafts create\`.

Exit codes:
  0  draft created OR draft reused (audit clean)
  1  audit blocked (\`audit_blocking\` / \`poster_slop\`), schema
     validation failure, or usage error
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)

Examples:
  localpulse drafts create event.json poster.jpg
  localpulse drafts create event.json poster.jpg --dry-run
  localpulse drafts create event.json poster.jpg --json
  localpulse drafts create event.json poster.jpg --quiet
`,
  "drafts.edit": `Usage: localpulse drafts edit <draft_id> [options]

View and update a draft's fields in place. Without --set, prints the
current draft fields (read-only — no audit). With --set, applies a
partial update.

The quality audit runs on the merged event_data and BLOCKS the edit
on any finding (parity with \`drafts create\` / \`events publish\`).
The PATCH is not committed when the audit fires — fix the rule's
complaint and re-run.

Arguments:
  draft_id                UUID of the draft to view or update.

Options:
  --set key=value         Set a field (repeatable for multiple fields).
  --dry-run               Compute the merged draft locally and print the
                          field diff (changes[]) without calling PATCH.
                          Pairs with --set; on its own it's a no-op.
  --json                  Output structured JSON.
  --help                  Show this help.

Values are auto-parsed: true/false → boolean, null → null,
JSON arrays/objects → parsed, everything else → string.

Key routing:
  Top-level draft fields go directly on the PATCH body:
    status, error_message, urls, ticket_url, location_hint,
    extra_context, metadata.
  Every other --set key is merged into \`event_data\`:
    title, description, description_paragraphs, event_datetime_ranges,
    venue_name, venue_city, event_type, tags, embed_urls, lineup_text,
    performers, pricing, ticketing_url, entities, is_cancelled,
    is_sold_out, is_postponed.
  Unknown keys are rejected. \`entities\` takes a JSON array of
  {name, entity_type, event_role?, description?, links?} — the server
  trims whitespace, null-coerces empty description/event_role, and
  drops empty links.

Exit codes:
  0  success
  1  validation / usage error (bad --set field, schema failure)
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)
  6  draft not found — the draft_id does not exist

Examples:
  localpulse drafts edit abc-123
  localpulse drafts edit abc-123 --set title="New Title"
  localpulse drafts edit abc-123 --set title="New Title" --dry-run --json
  localpulse drafts edit abc-123 --set is_sold_out=true
  localpulse drafts edit abc-123 --set 'tags=["techno","house"]'
  localpulse drafts edit abc-123 --set status=failed --set error_message="manual"
  localpulse drafts edit abc-123 --json
`,
  "drafts.schema": `Usage: localpulse drafts schema [--field <path>]

Print the JSON Schema describing the event-input payload that
\`localpulse drafts lint\`, \`localpulse drafts create\`, and
\`localpulse events publish\` all parse against. Read this once and you
have the structural contract — pre-empts schema-shape mistakes that
would otherwise burn audit/lint rounds.

Options:
  --field <path>     Print the JSON Schema fragment at this dotted-bracket
                     path. Path syntax matches the field paths in audit
                     findings: \`description.intro\`, \`pricing.amount\`,
                     \`entities[].links[].type\`, \`event_datetime_ranges[].start\`.
                     Empty bracket \`[]\` resolves the array's \`items\`
                     schema. Unknown paths exit non-zero with the nearest
                     valid prefix.
  --json             Universal flag; output is always JSON for this command
                     (the schema is the payload).
  --help             Show this help.

The editorial charter (voice, paragraphs, lineup, integrity, …) is a
separate concern and lives on the \`/dev\` devdocs page. Audit findings
emitted by \`drafts lint\` and \`drafts create\` carry the violated rule's
text inline plus a charter anchor — read them at the failure site.

Exit codes:
  0  schema printed
  1  unknown --field path (the error names the nearest valid prefix)

Examples:
  localpulse drafts schema
  localpulse drafts schema --field 'embed_urls[]'
  localpulse drafts schema --field 'entities[].links[].type'
  localpulse drafts schema --field 'event_datetime_ranges[].start'
  localpulse drafts schema | jq '.properties.pricing'
`,
  "drafts.lint": `Usage: localpulse drafts lint <event.json> [--poster <path>]

Schema validate and run the quality audit on a local event JSON file.
Liveness probes against each ${MUSIC_PROVIDERS_SLASHED} URL run
unconditionally — fabricated artist IDs that pass shape validation but
don't resolve to a real resource are caught at the same gate as
\`events publish\`. Transient probe failures (timeout / 429 / 5xx)
retry once before they block.

Pass \`--poster <path>\` to additionally run the poster-content audit
(file-size floor, dimension floor, placeholder-hash blocklist,
aspect-ratio sanity, intra-session reuse) on a local poster file. No
network for that vector — failures appear under \`poster_findings\`
alongside the event-data findings.

Arguments:
  event.json    Path to a JSON file matching the EventDraftData schema
                (or "-" for stdin).

Exit codes:
  0    Schema valid, audit clean, and every probed URL reachable.
  1    Schema invalid, audit findings present, poster findings present, or file unreadable.

Options:
  --poster <path>   Run the poster-content audit on this poster file offline.
  --json            Print a structured JSON report to stdout.
  --help            Show this help.

Examples:
  localpulse drafts lint event.json
  cat event.json | localpulse drafts lint -
  localpulse drafts lint event.json --poster poster.jpg
  localpulse drafts lint event.json --json | jq '.findings'
`,
  "drafts.delete": `Usage: localpulse drafts delete [<draft_id>] [--status <s>] [--older-than <duration>] [--if-exists] [--dry-run]

Delete an event draft by ID, or a batch matching --status / --older-than.

Two modes:
  Single  Pass a positional <draft_id>. Mutually exclusive with --status.
  Batch   Pass --status <s> [--older-than <duration>]. Lists matching drafts
          via the same server-side filter as \`drafts list --status\` and
          deletes them one by one.

Arguments:
  draft_id       UUID of the draft to delete (single mode).

Options:
  --status <uploading|processing|ready|failed>
                 Delete every draft matching this status.
  --older-than <duration>
                 Restrict the batch to drafts whose updated_at is older than
                 the given duration. Examples: 1h, 24h, 7d, 30m.
                 Requires --status.
  --if-exists    Treat 'draft not found' as success
                 (\`code: "draft_already_absent"\`, exit 0). Makes the
                 delete idempotent.
  --dry-run      Print the IDs that would be deleted (would_delete[])
                 without calling DELETE. Pairs with --status / --older-than.
  --json         Output structured JSON.
  --quiet        One deleted ID per stdout line. Short form -q.
  --help         Show this help.

Exit codes:
  0  deleted (or already absent under --if-exists)
  1  usage error (missing target; conflicting arguments)
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)
  6  draft not found — single-ID mode without --if-exists

Examples:
  localpulse drafts delete 9c55138b-67bd-4e58-bbfe-42fd3624c645
  localpulse drafts delete 9c55138b-67bd-4e58-bbfe-42fd3624c645 --if-exists
  localpulse drafts delete --status failed --dry-run --json
  localpulse drafts delete --status failed --older-than 24h
  localpulse drafts list --quiet | xargs -n1 localpulse drafts delete
`,
  "drafts.publish": `Usage: localpulse drafts publish <draft_id>

Publish an existing draft by ID. Reuses media already uploaded to the
server (no local event.json or poster files required) and runs the
quality audit on the stored event_data before calling the publish
endpoint.

A quality audit runs and BLOCKS publish on any finding (parity with
\`events publish\`). The backend trusts whatever was last validated
when the draft was created/edited (no re-audit on publish), so this
client-side gate catches drafts that drifted across CLI versions or
via direct DB edits. The only declarative escape is
\`is_music_event: false\` in the draft's event_data (suppresses the
music-specific gates on non-music events).

Idempotency:
  Publish runs synchronously inside the backend with a metadata-first
  dedupe (title, venue, datetime, ticketing/embed URLs). A duplicate
  exits 5 with the canonical event URL — do not retry, use the
  returned URL or edit the existing event.

Arguments:
  draft_id      UUID of the draft to publish.

Options:
  --json        Print structured JSON to stdout instead of human text.
  --quiet       Print just the published event URL to stdout. Short form -q.
  --help        Show this help.

Quality checklist (audit findings carry the violated rule's text inline plus a charter anchor; the full prose lives on the \`/dev\` devdocs page):
  - description.intro: 1–2 sentences, ≥60 chars, ≥10 words. The hook —
    headliner + venue space + one concrete fact. No title echo.
  - description.lineup_focus: 1–4 sentences. Who is playing and why this
    pairing matters tonight.
  - description.experience_focus: 1–4 sentences. What the night feels like —
    room character, audience format, time arc. No logistics (doors/start/end)
    — those live in lineup_text. No inline separators (·, |, –, —, •, /).
  - entities: only create one when there's a canonical link. Venues,
    venue rooms, absent actors, dead composers, and redundant band
    members do NOT get entities.
  - embed_urls: music events carry exactly ONE ${MUSIC_PROVIDERS_SLASHED}
    link — the headliner's. Never invent URLs — omit if uncertain.
  - ticketing_url: the real buy flow, not the event detail page.
  - tags: no venue names / rooms / event titles.

Iteration tip: fix audit findings via \`localpulse drafts edit\`
before re-running publish. The audit blocks before the publish call
so a blocked attempt costs no server work.

Flow:
  1. GET /api/drafts/{id}                     (fetch stored event_data)
  2. Run quality audit on event_data — blocks on any finding
  3. POST /api/drafts/{id}/publish            (PublishService: dedupe + insert + reparent media)

Exit codes:
  0  published
  1  audit blocked (\`audit_blocking\`), schema invalid (\`schema_invalid\`),
     or usage error
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)
  5  duplicate event — a matching event already exists; do not retry,
     use the returned URL or edit the existing event
  6  draft not found — the draft_id does not exist

Examples:
  localpulse drafts publish 9c55138b-67bd-4e58-bbfe-42fd3624c645
  localpulse drafts publish 9c55138b-67bd-4e58-bbfe-42fd3624c645 --json
  localpulse drafts publish 9c55138b-67bd-4e58-bbfe-42fd3624c645 --quiet
  localpulse drafts list -q | xargs -n1 localpulse drafts publish
`,
  events: `Usage: localpulse events <publish|search|show|edit> [options]

Subcommands:
  publish  Publish an event to Local Pulse from event JSON + poster
  search   Search upcoming events
  show     View details of a published event (read-only)
  edit     Update published event fields (requires --set)

Run \`localpulse events <subcommand> --help\` for subcommand details.

Exit codes:
  0  success
  1  validation / usage / general error
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)
  5  duplicate event — publish found an existing match; do not retry
  6  event not found — show / edit targeted a missing poster_id

Examples:
  localpulse events publish event.json poster.jpg
  localpulse events search "amsterdam"
  localpulse events show <poster_id>
  localpulse events edit <poster_id> --set is_sold_out=true
`,
  "events.publish": `Usage: localpulse events publish <event.json> <poster.jpg> [extra1] [extra2]

Publish an event to Local Pulse from a structured JSON file plus one or more
media files. The event JSON maps 1:1 onto the rendered event page. Whatever
you put in JSON is what shows up on the event page.

A quality audit runs before publishing. Any finding blocks — fix it in
the JSON. There is no per-invocation override for music-specific gates
(missing embeds, missing performers/entities); for non-music events
declare \`is_music_event: false\` in the JSON and those gates are
skipped at the source.

Arguments:
  event.json    Path to a JSON file matching the EventDraftData schema (or "-" for stdin).
  poster.jpg    Primary poster image. JPEG / PNG / WebP / MP4 (video).
                Must be ≥20 KB, ≥600×600 px, aspect ≤4:1; known-placeholder
                hashes and intra-session reuse hard-block publish. Failures
                emit \`code: "poster_slop"\` with a \`fix_poster\` next_action.
  extra1..2     Up to 2 additional media files (image or video).

Event JSON shape (all required fields must be present):

  {
    "title": "Omar Souleyman",
    "venue_name": "Melkweg",
    "venue_city": "Amsterdam",
    "event_type": "concert",
    "tags": ["dabke", "techno", "energetic"],
    "description": {
      "intro": "Omar Souleyman returns to Melkweg with a full live band.",
      "lineup_focus": "Souleyman tours the dabke catalogue with two longtime collaborators on percussion. The set leans into the keyboard-and-saz duo format. Expect mejwiz lines doubled by trance synths.",
      "experience_focus": "The Max room runs hot for this one. Doors are at the front; the bar stays open through the set. Bring earplugs and a willingness to move."
    },
    "performers": ["Omar Souleyman"],
    "lineup_text": "Featuring Omar Souleyman.",
    "ticketing_url": "https://example.com/tickets",
    "event_datetime_ranges": [
      {
        "start": "2026-05-21T20:00:00+02:00",
        "stop":  "2026-05-21T23:00:00+02:00"
      }
    ],
    "pricing": { "free": false, "amount": 18, "currency": "EUR" },
    "embed_urls": [
      { "url": "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak", "platform": "spotify" }
    ],
    "is_cancelled": false,
    "is_sold_out":  false,
    "is_postponed": false
  }

Required fields: title, venue_name, event_datetime_ranges (>=1 row),
description.intro, description.lineup_focus, description.experience_focus.
Optional but rendered: tags, performers, lineup_text, pricing, embed_urls,
ticketing_url, event_type, venue_city, status flags. Tags are free entry —
backend lowercases, slugifies, and dedupes.

Options:
  --dry-run                               Validate and audit locally; no upload.
  --json                                  Print structured JSON to stdout
                                          instead of human text.
  --quiet                                 Print just the published event URL.
                                          Short form -q.
  --help                                  Show this help.

Quality checklist (audit findings carry the violated rule's text inline plus a charter anchor; the full prose lives on the \`/dev\` devdocs page):
  - description.intro: 1–2 sentences, ≥60 chars, ≥10 words. The hook —
    headliner + venue space + one concrete fact. No title echo.
  - description.lineup_focus: 1–4 sentences. Who is playing and why this
    pairing matters tonight.
  - description.experience_focus: 1–4 sentences. What the night feels like —
    room character, audience format, time arc. No logistics (doors/start/end)
    — those live in lineup_text. No inline separators (·, |, –, —, •, /).
  - entities: only create one when there's a canonical link. Venues,
    venue rooms, absent actors, dead composers, and redundant band
    members do NOT get entities.
  - embed_urls: music events carry exactly ONE ${MUSIC_PROVIDERS_SLASHED}
    link — the headliner's. Never invent URLs — omit if uncertain.
  - ticketing_url: the real buy flow, not the event detail page.
  - tags: no venue names / rooms / event titles.
  - poster: real event image, ≥20 KB, ≥600×600 px, aspect ≤4:1.

Audit findings must be fixed before publish — use
\`localpulse drafts lint event.json\` offline until clean. For non-music
events, set \`is_music_event: false\` in the JSON so the music-specific
gates (embeds, performers/entities) are skipped at the source.

Flow:
  1. Validate event JSON schema (URL shape, datetime, entities, types)
  2. Run quality audit — blocks on any finding. Music-specific gates
     are skipped when the JSON declares \`is_music_event: false\`.
  3. POST /api/drafts                         (create draft)
  4. POST /api/drafts/{id}/media (per file)   (upload primary + extras)
  5. PATCH /api/drafts/{id}                   (set event_data = parsed JSON)
  6. POST /api/drafts/{id}/publish            (dedupe + insert)

Exit codes:
  0  published
  1  schema invalid or audit blocked (fix the finding in the JSON; for
     non-music events declare \`is_music_event: false\` to skip the
     music-specific gates)
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)
  5  duplicate event — a matching event already exists; do not retry,
     use the returned URL or edit the existing event

Examples:
  localpulse events publish event.json poster.jpg
  localpulse events publish event.json poster.jpg flyer.png clip.mp4
  cat event.json | localpulse events publish - poster.jpg
  localpulse events publish event.json poster.jpg --dry-run
  localpulse events publish event.json poster.jpg --json
  localpulse events publish event.json poster.jpg --quiet
`,
  "events.search": `Usage: localpulse events search <query> [options]

Search events on Local Pulse. Returns upcoming events by default.

Arguments:
  query                 Free-text search query

Options:
  --city <text>         Filter by city
  --date <today|weekend|upcoming>  Time intent filter (default: upcoming)
  --tz <timezone>       IANA timezone (requires --date)
  --all                 Include past events
  --json                Output structured JSON
  --quiet               One frontend URL per stdout line. Short form -q.
  --limit <n>           Results per page (1-25, default 10)
  --cursor <n>          Pagination offset
  --help                Show this help

Exit codes:
  0  success
  1  usage error (missing query, bad --limit, etc.)
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)

Examples:
  localpulse events search "amsterdam"
  localpulse events search "techno" --city Amsterdam
  localpulse events search "festival" --date weekend --tz Europe/Amsterdam
  localpulse events search "amsterdam" --all
  localpulse events search "berlin" --json
  localpulse events search "amsterdam" --quiet
  localpulse events search "amsterdam" --json | jq '.results[].frontend_url'
`,
  "events.show": `Usage: localpulse events show <poster_id> [options]

View details of a published event. Read-only — no audit, no mutation.
To change a field, use \`localpulse events edit <poster_id>\`.

Arguments:
  poster_id               Poster UUID of the published event.

Options:
  --json                  Output structured JSON
                          ({ status: "success", code: "event_show",
                            poster_id, event, media }).
  --help                  Show this help.

Exit codes:
  0  success
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)
  6  event not found — the poster_id does not exist

Examples:
  localpulse events show abc-123
  localpulse events show abc-123 --json
  localpulse events show abc-123 --json | jq '.event.ticketing_url'
`,
  "events.edit": `Usage: localpulse events edit <poster_id> --set key=value [--set key=value ...]

Update published event fields. \`--set\` is required — running
\`localpulse events edit <poster_id>\` without it errors and points
at \`localpulse events show\` for the read.

Arguments:
  poster_id               Poster UUID of the published event

Options:
  --set key=value         Set a field (repeatable for multiple fields).
                          Required.
  --dry-run               Compute the merged event locally and print the
                          field diff (changes[]) without calling PATCH.
                          Requires --set.
  --json                  Output structured JSON.
  --help                  Show this help.

  Values are auto-parsed: true/false → boolean, null → null,
  JSON arrays/objects → parsed, everything else → string.

Event fields:
  title, description, event_datetime, event_datetimes,
  ticketing_url, pricing, is_cancelled, is_sold_out, is_postponed,
  tags, event_type, venue_city, lineup_text, embed_urls,
  description_paragraphs, entities.

  \`entities\` replaces the full list atomically — takes a JSON
  array of {name, entity_type, event_role?, description?, links?}
  and routes to \`PUT /api/events/{id}/entities\` (one transaction,
  one search-index rebuild). Unknown keys on \`--set\` are rejected.

Examples:
  # Update event title
  localpulse events edit abc-123 --set title="Updated Event Name"

  # Preview the diff before writing
  localpulse events edit abc-123 --set title="X" --dry-run --json

  # Mark as sold out
  localpulse events edit abc-123 --set is_sold_out=true

  # Update multiple fields
  localpulse events edit abc-123 --set title="New Name" --set is_cancelled=false

  # Set tags (JSON array)
  localpulse events edit abc-123 --set 'tags=["techno","house"]'

  # Replace entities (atomic; one search-blob rebuild)
  localpulse events edit abc-123 --set 'entities=[{"name":"Iguana Death Cult","entity_type":"performer","links":[{"type":"spotify","url":"https://open.spotify.com/artist/3krOZK9c8q5QOdt9QSdEV8"}]}]'

  # JSON output for programmatic use
  localpulse events edit abc-123 --set title="X" --json

To view current fields, use \`localpulse events show <poster_id>\`.

Exit codes:
  0  success
  1  usage / validation error (missing --set, bad --set field)
  2  authentication error (401/403)
  3  server error (5xx)
  4  pairing required (non-TTY, no credentials)
  6  event not found — the poster_id does not exist
`,
  config: `Usage: localpulse config [command]

Without a command, shows the current configuration.

Commands:
  set api-url <url>   Set the API base URL
  reset               Reset config to defaults (production)

Options:
  --json              Output structured JSON
  --help              Show this help

Exit codes:
  0  success
  1  usage error (missing or bad argument)

Examples:
  localpulse config
  localpulse config set api-url http://localhost:8000
  localpulse config set api-url https://localpulse.nl
  localpulse config reset
  localpulse config --json
`,
};
