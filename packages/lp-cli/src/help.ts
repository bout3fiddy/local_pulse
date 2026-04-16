export function rootHelp(): string {
  return `Usage: localpulse <command> [options]

Commands:
  publish        Publish an event (audit-blocking; run \`drafts lint\` first)
  drafts list    List your submission drafts
  drafts create  Create a draft without publishing
  drafts guide   Print the editorial charter agents should write to
  drafts lint    Schema + quality audit on a local JSON (no network)
  drafts delete  Delete a draft by ID
  search         Search upcoming events
  edit           View and update published event fields
  auth           Login and logout
  config         View and change CLI configuration

Options:
  --help     Show help
  --version  Show version
  --json     Output structured JSON (supported by all commands)

Environment:
  LP_TOKEN    Override stored auth token
  LP_API_URL  Override API base URL (highest priority)

Quick start:
  localpulse auth login --token <token>
  localpulse search "amsterdam"
  localpulse publish event.json poster.jpg
  localpulse drafts create event.json poster.jpg
  localpulse drafts list
  localpulse drafts guide
  localpulse drafts lint event.json
  localpulse edit <poster_id>

Local dev:
  localpulse config set api-url http://localhost:8000
  localpulse search "amsterdam"
  localpulse config reset
`;
}

export function configHelp(): string {
  return `Usage: localpulse config [command]

Without a command, shows the current configuration.

Commands:
  set api-url <url>   Set the API base URL
  reset               Reset config to defaults (production)

Options:
  --json              Output structured JSON
  --help              Show this help

Examples:
  localpulse config
  localpulse config set api-url http://localhost:8000
  localpulse config set api-url https://localpulse.nl
  localpulse config reset
  localpulse config --json
`;
}

export function authHelp(): string {
  return `Usage: localpulse auth <command>

Commands:
  login    Authenticate with a Local Pulse CLI token
  logout   Remove stored credentials
  status   Check authentication status and verify token

Examples:
  localpulse auth login --token lp_cli_...
  localpulse auth status
  localpulse auth status --json
  localpulse auth logout
`;
}

export function authLoginHelp(): string {
  return `Usage: localpulse auth login [--token <token>]

Options:
  --token <token>        Local Pulse CLI token
  --api-url <url>        Override API base URL
  --json                 Output structured JSON
  --help                 Show this help

Without --token, prompts interactively (visit https://localpulse.nl/dev to create a token).

Examples:
  localpulse auth login --token lp_cli_...
  localpulse auth login --token lp_cli_... --json
  LP_TOKEN=lp_cli_... localpulse auth login
`;
}

export function publishHelp(): string {
  return `Usage: localpulse publish <event.json> <poster.jpg> [extra1] [extra2]

Publish an event to Local Pulse from a structured JSON file plus one or more
media files. The event JSON maps 1:1 onto the rendered event page. Whatever
you put in JSON is what shows up on the event page.

A quality audit runs before publishing. If the audit finds issues, publish
is blocked. Use --force to bypass the audit.

Arguments:
  event.json    Path to a JSON file matching the EventDraftData schema (or "-" for stdin).
  poster.jpg    Primary poster image. JPEG / PNG / WebP / MP4 (video).
  extra1..2     Up to 2 additional media files (image or video).

Event JSON shape (all required fields must be present):

  {
    "title": "Omar Souleyman",
    "venue_name": "Melkweg",
    "venue_city": "Amsterdam",
    "event_type": "concert",
    "tags": ["dabke", "techno", "energetic"],
    "description": "The dabketechno phenomenon returns to Melkweg.",
    "description_paragraphs": [
      "First body paragraph...",
      "Second body paragraph..."
    ],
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

Required fields: title, venue_name, event_datetime_ranges (>=1 row).
Optional but rendered: description, description_paragraphs, tags, performers,
lineup_text, pricing, embed_urls, ticketing_url, event_type, venue_city,
status flags. Tags are free entry — backend lowercases, slugifies, and dedupes.

Options:
  --dry-run     Validate and audit locally; no upload.
  --force       Bypass the quality audit.
  --json        Print structured JSON to stdout instead of human text.
  --help        Show this help.

Quality checklist (see \`localpulse drafts guide\` for the full charter):
  - description: 1–2 sentence hook, not a copy of paragraph[0].
  - description_paragraphs: 2–3 sentences, ≤60 words, ≤200 chars.
    Event copy is about the EVENT, not the performer's biography.
    No logistics (doors/start/end) — those live in lineup_text.
    No inline separators (·, |, –, —, •) — use sentences or newlines.
  - entities: only create one when there's a canonical link. Venues,
    venue rooms, absent actors, dead composers, and redundant band
    members do NOT get entities.
  - embed_urls: music events carry at least one Spotify / SoundCloud
    / YouTube link. Never invent URLs — omit if uncertain.
  - ticketing_url: the real buy flow, not the event detail page.
  - tags: no venue names / rooms / event titles.

Audit BLOCKS publish on warnings (unlike \`drafts create\` which only
warns). Run \`localpulse drafts lint event.json\` until clean first.
\`--force\` bypasses the audit — use only when you're sure.

Flow:
  1. Validate event JSON schema
  2. Run quality audit (blocks if issues found, unless --force)
  3. POST /api/drafts                         (create draft)
  4. POST /api/drafts/{id}/media (per file)   (upload primary + extras)
  5. PATCH /api/drafts/{id}                   (set event_data = parsed JSON)
  6. POST /api/drafts/{id}/publish            (dedupe + insert)

On duplicate detection the CLI exits non-zero with the backend's reason.

Examples:
  localpulse publish event.json poster.jpg
  localpulse publish event.json poster.jpg flyer.png clip.mp4
  cat event.json | localpulse publish - poster.jpg
  localpulse publish event.json poster.jpg --dry-run
  localpulse publish event.json poster.jpg --force
  localpulse publish event.json poster.jpg --json
`;
}

export function searchHelp(): string {
  return `Usage: localpulse search <query> [options]

Search events on Local Pulse. Returns upcoming events by default.

Arguments:
  query                 Free-text search query

Options:
  --city <text>         Filter by city
  --date <today|weekend|upcoming>  Time intent filter (default: upcoming)
  --tz <timezone>       IANA timezone (requires --date)
  --all                 Include past events
  --json                Output structured JSON
  --limit <n>           Results per page (1-25, default 10)
  --cursor <n>          Pagination offset
  --help                Show this help

Examples:
  localpulse search "amsterdam"
  localpulse search "techno" --city Amsterdam
  localpulse search "festival" --date weekend --tz Europe/Amsterdam
  localpulse search "amsterdam" --all
  localpulse search "berlin" --json
  localpulse search "amsterdam" --json | jq '.results[].frontend_url'
`;
}

export function editHelp(): string {
  return `Usage: localpulse edit <poster_id> [options]

View and update published event fields. Without --set, prints the current
editable values. With --set, applies partial updates to the event.

Arguments:
  poster_id               Poster UUID of the published event

View current fields:
  localpulse edit <poster_id>              Show all editable fields
  localpulse edit <poster_id> --json       Output as structured JSON

Update event fields:
  --set key=value         Set a field (repeatable for multiple fields)
  --json                  Output full updated event detail as JSON

  Values are auto-parsed: true/false → boolean, null → null,
  JSON arrays/objects → parsed, everything else → string.

Options:
  --json                  Output structured JSON
  --help                  Show this help

Event fields:
  title, description, event_datetime, event_datetimes,
  ticketing_url, pricing, is_cancelled, is_sold_out, is_postponed,
  tags, event_type, venue_city, lineup_text, embed_urls,
  description_paragraphs, entities (read-only, manage via webapp/API)

Examples:
  # View editable fields
  localpulse edit abc-123

  # Update event title
  localpulse edit abc-123 --set title="Updated Event Name"

  # Mark as sold out
  localpulse edit abc-123 --set is_sold_out=true

  # Update multiple fields
  localpulse edit abc-123 --set title="New Name" --set is_cancelled=false

  # Set tags (JSON array)
  localpulse edit abc-123 --set 'tags=["techno","house"]'

  # JSON output for programmatic use
  localpulse edit abc-123 --json
  localpulse edit abc-123 --set title="X" --json
`;
}

export function draftsHelp(): string {
  return `Usage: localpulse drafts <list|create|guide|lint|delete> [options]

Subcommands:
  list     List your event submission drafts
  create   Create a draft without publishing
  guide    Print the editorial quality charter (see \`--section\` for subset)
  lint     Schema validate + quality audit on a local JSON (no network)
  delete   Delete a draft by ID

Run \`localpulse drafts <subcommand> --help\` for subcommand details.

Iteration loop:
  1. Write event.json.
  2. \`localpulse drafts lint event.json\` — fix until clean.
  3. \`localpulse drafts create event.json poster.jpg\` — read the
     post-create summary card; refine the draft in the web editor.

Examples:
  localpulse drafts list
  localpulse drafts list --status failed
  localpulse drafts guide
  localpulse drafts guide --section entities
  localpulse drafts lint event.json
  localpulse drafts create event.json poster.jpg
  localpulse drafts delete abc-123
`;
}

export function draftsListHelp(): string {
  return `Usage: localpulse drafts list [options]

List your event submission drafts and their status.

Options:
  --status <uploading|processing|ready|failed>  Filter by status
  --json                Output structured JSON
  --help                Show this help

Examples:
  localpulse drafts list
  localpulse drafts list --status failed
  localpulse drafts list --json
  localpulse drafts list --json | jq '.counts'
`;
}

export function draftsCreateHelp(): string {
  return `Usage: localpulse drafts create <event.json> <poster.jpg> [extra1] [extra2]

Create an event draft without publishing. The draft is uploaded and set to
"ready" status. You can review and publish it later via the web editor.

A quality audit runs and prints warnings, but does not block draft creation.

Arguments:
  event.json    Path to a JSON file matching the EventDraftData schema (or "-" for stdin).
  poster.jpg    Primary poster image. JPEG / PNG / WebP / MP4 (video).
  extra1..2     Up to 2 additional media files (image or video).

Options:
  --dry-run     Validate and audit locally; no upload.
  --force       Suppress audit warnings.
  --json        Print structured JSON to stdout instead of human text.
  --help        Show this help.

Quality checklist (see \`localpulse drafts guide\` for the full charter):
  - description: 1–2 sentence hook, not a copy of paragraph[0].
  - description_paragraphs: 2–3 sentences, ≤60 words, ≤200 chars.
    Event copy is about the EVENT, not the performer's biography.
    No logistics (doors/start/end) — those live in lineup_text.
    No inline separators (·, |, –, —, •, /) — use sentences or newlines.
  - entities: only create one when there's a canonical link. Venues,
    venue rooms, absent actors, dead composers, and redundant band
    members do NOT get entities.
  - embed_urls: music events carry exactly ONE Spotify / SoundCloud /
    YouTube link — the headliner's. Never invent URLs — omit if uncertain.
  - ticketing_url: the real buy flow, not the event detail page.
  - tags: no venue names / rooms / event titles.

Iteration tip: run \`localpulse drafts lint event.json\` offline until
the audit is clean before calling \`drafts create\`.

Examples:
  localpulse drafts create event.json poster.jpg
  localpulse drafts create event.json poster.jpg --dry-run
  localpulse drafts create event.json poster.jpg --json
`;
}

export function draftsGuideHelp(): string {
  return `Usage: localpulse drafts guide [--section <name>]

Print the editorial quality charter — the rules great event drafts
follow. The CLI audit and \`drafts lint\` warn against these rules.

Options:
  --section <name>   Print only one section. Names:
                     architecture, venue, specificity, paragraphs,
                     description, rhythm, mining, voice, entities, embeds,
                     performers, lineup, tags, pricing, translation,
                     integrity, workflow.
  --help             Show this help.

Start with \`architecture\` — it's the single most important rule
(event description is about the event, not the performer).

Examples:
  localpulse drafts guide
  localpulse drafts guide --section architecture
  localpulse drafts guide --section specificity
  localpulse drafts guide --section voice
`;
}

export function draftsLintHelp(): string {
  return `Usage: localpulse drafts lint <event.json>

Schema validate and run the quality audit on a local event JSON file,
offline (no network, no poster required). Use this to iterate on your
draft JSON before calling \`drafts create\`.

Arguments:
  event.json    Path to a JSON file matching the EventDraftData schema
                (or "-" for stdin).

Exit codes:
  0    Schema valid. Audit may have warnings (printed but non-fatal).
  1    Schema invalid or file unreadable.

Options:
  --json        Print a structured JSON report to stdout.
  --help        Show this help.

Examples:
  localpulse drafts lint event.json
  cat event.json | localpulse drafts lint -
  localpulse drafts lint event.json --json | jq '.findings'
`;
}

export function draftsDeleteHelp(): string {
  return `Usage: localpulse drafts delete <draft_id>

Delete an event draft by ID. Useful for clearing test drafts while
iterating locally. Backed by DELETE /api/drafts/<id>.

Arguments:
  draft_id      UUID of the draft to delete.

Options:
  --json        Output structured JSON.
  --help        Show this help.

Examples:
  localpulse drafts delete 9c55138b-67bd-4e58-bbfe-42fd3624c645
  localpulse drafts list --json | jq -r '.drafts[].id' | xargs -n1 localpulse drafts delete
`;
}
