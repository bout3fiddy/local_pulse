/**
 * Verbatim `localpulse <cmd> --help` output, keyed by Command.id.
 */

export const HELP_TEXTS: Record<string, string> = {
  root: `Usage: localpulse <command> [options]

Read-only CLI for the Local Pulse local-events data catalog. No authentication required.

Commands:
  cities         List cities with upcoming event counts and JSON/ICS feed URLs
  events list    List upcoming events with optional filters and SQL offset pagination
  events show    Inspect full structured details for one event
  config         View or update the target API URL

Options:
  --help     Show help
  --version  Show version
  --json     Output structured JSON (supported by all commands)
  --quiet    One bare value per stdout line (slugs / poster IDs); short form -q

Environment:
  LP_API_URL  Override API base URL (default: https://localpulse.nl)

Exit codes:
  0  success
  1  usage / general error
  3  server error (5xx)
  6  resource not found

Quick start:
  localpulse cities
  localpulse events list --city amsterdam
  localpulse events list --city utrecht --free --limit 100
  localpulse events show <poster_id>
`,
  cities: `Usage: localpulse cities [options]

List all cities in the Local Pulse catalog with venue counts, time-bucket counts,
and direct JSON/iCalendar feed URLs (fetches GET /catalog.json).

Options:
  --json     Output structured JSON
  --quiet    Print one city slug per stdout line (short form -q)
  --help     Show this help

Examples:
  localpulse cities
  localpulse cities --json
  localpulse cities --quiet
`,
  events: `Usage: localpulse events <list|show> [options]

Subcommands:
  list   List upcoming structured events with optional filters
  show   Inspect full structured details for one event by poster_id

Run \`localpulse events <subcommand> --help\` for subcommand details.

Examples:
  localpulse events list --city amsterdam
  localpulse events list --city utrecht --free --limit 100
  localpulse events show <poster_id>
`,
  "events.list": `Usage: localpulse events list [options]

List upcoming structured events from GET /api/events.

Options:
  --city <city>       Filter by city name or slug
  --kind <type>       Filter by event_type (e.g. concert, club, exhibition)
  --free              Only show free events
  --date-from <iso>   Lower bound ISO-8601 date or datetime
  --date-to <iso>     Upper bound ISO-8601 date or datetime
  --limit <n>         Results per page (1-1000, default 50)
  --offset <n>        SQL offset (>= 0, default 0)
  --json              Output structured JSON
  --quiet             Print one poster_id per stdout line (short form -q)
  --help              Show this help

Examples:
  localpulse events list
  localpulse events list --city amsterdam --limit 200
  localpulse events list --city rotterdam --kind concert --free
  localpulse events list --date-from 2026-05-01 --date-to 2026-05-07 --json
  localpulse events list --city amsterdam --offset 50 --limit 50 --quiet
`,
  "events.show": `Usage: localpulse events show <poster_id> [options]

Inspect full structured details for a single published event (GET /api/events/<poster_id>).

Arguments:
  poster_id   Poster UUID of the event

Options:
  --json      Output structured JSON
  --help      Show this help

Exit codes:
  0  success
  1  usage / general error
  3  server error (5xx)
  6  event not found

Examples:
  localpulse events show <poster_id>
  localpulse events show <poster_id> --json
`,
  config: `Usage: localpulse config [set api-url <url> | reset]

View or update CLI configuration (~/.config/localpulse/config.json).

Subcommands:
  set api-url <url>   Set the API base URL
  reset               Reset config to defaults (https://localpulse.nl)

Options:
  --json   Output structured JSON
  --help   Show this help

Examples:
  localpulse config
  localpulse config set api-url http://localhost:8000
  localpulse config reset
  localpulse config --json
`,
};

export const CLI_HELP_TEXTS = HELP_TEXTS;
