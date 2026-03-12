import { createInterface } from "node:readline/promises";
import { stdin, stdout } from "node:process";

import { hasOption, parseArgv, readNumberOption, readStringArrayOption, readStringOption } from "./lib/argv";
import { requireToken } from "./lib/auth";
import { searchCliEvents } from "./lib/cli-read-client";
import type { SearchEventCard } from "./lib/cli-read-types";
import {
  deleteCredentials,
  getCredentialsPath,
  getDefaultApiUrl,
  resolveApiUrl,
} from "./lib/credentials";
import { loginWithToken } from "./lib/login";
import { exitCodeForError, printError } from "./lib/output";
import { readResearchPayload } from "./lib/research-reader";
import {
  generateResearchSkeleton,
  mapResearchToUploadFields,
  stitchResearchContext,
} from "./lib/research-schema";
import { isLikelyCliToken } from "./lib/token";
import {
  type UploadPosterResult,
  uploadPoster,
} from "./lib/upload-client";

const VERSION = "0.1.0";

const FLAT_STITCH_FLAGS = ["performers", "genre", "socials", "organizer", "price"] as const;

void main(process.argv.slice(2));

async function main(argv: string[]): Promise<void> {
  if (argv.length === 0 || argv[0] === "--help" || argv[0] === "-h") {
    stdout.write(rootHelp());
    return;
  }

  if (argv[0] === "--version") {
    stdout.write(`${VERSION}\n`);
    return;
  }

  const [command, ...rest] = argv;
  const parsed = parseArgv(rest);

  try {
    switch (command) {
      case "auth":
        await runAuth(parsed);
        break;
      case "ingest":
        await runIngest(parsed);
        break;
      case "search":
        await runSearch(parsed);
        break;
      default:
        throw new Error(`Unknown command: ${command}. Run \`lp --help\` for usage.`);
    }
  } catch (error) {
    printError(error);
    process.exitCode = exitCodeForError(error);
  }
}

async function runAuth(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help") && parsed.positionals.length === 0) {
    stdout.write(authHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  if (!subcommand || (subcommand !== "login" && subcommand !== "logout")) {
    throw new Error("Usage: lp auth <login|logout>. Run `lp auth --help` for details.");
  }

  if (subcommand === "login") {
    await runAuthLogin(parsed);
  } else {
    await runAuthLogout();
  }
}

async function runAuthLogin(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(authLoginHelp());
    return;
  }

  const apiUrl = readStringOption(parsed, "api-url")?.trim() || getDefaultApiUrl();
  const token = await resolveLoginToken(readStringOption(parsed, "token"));
  if (!isLikelyCliToken(token)) {
    throw new Error("Invalid token format. Expected lp_cli_<uuid>_<secret>.");
  }

  const result = await loginWithToken(apiUrl, token);
  stdout.write(`Authenticated. Credentials saved to ${result.credentials_path}\n`);
}

async function runAuthLogout(): Promise<void> {
  const deleted = await deleteCredentials();
  if (deleted) {
    stdout.write("Logged out. Credentials removed.\n");
  } else {
    stdout.write("No credentials found.\n");
  }
}

async function runIngest(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(ingestHelp());
    return;
  }

  if (hasOption(parsed, "generate-skeleton")) {
    stdout.write(`${JSON.stringify(generateResearchSkeleton(), null, 2)}\n`);
    return;
  }

  if (parsed.positionals.length !== 1) {
    throw new Error("Usage: lp ingest <file> [options]. Run `lp ingest --help` for details.");
  }

  const file = parsed.positionals[0];
  const researchPath = readStringOption(parsed, "research");

  if (researchPath) {
    const usedFlatFlags = FLAT_STITCH_FLAGS.filter((f) => hasOption(parsed, f));
    if (usedFlatFlags.length > 0) {
      throw new Error(
        `--research and --${usedFlatFlags[0]} are mutually exclusive. Use --research for structured input or flat flags, not both.`,
      );
    }
  }

  const apiUrl = await resolveApiUrl();
  const dryRun = hasOption(parsed, "dry-run");
  const token = dryRun ? "" : await requireToken();

  let context: string | undefined;
  let title: string | undefined;
  let datetime: string | undefined;
  let city: string | undefined;
  let venue: string | undefined;
  let venuePlaceId: string | undefined;
  let urls: string[] | undefined;
  let ticketUrl: string | undefined;

  if (researchPath) {
    const payload = await readResearchPayload(researchPath);
    const mapped = mapResearchToUploadFields(payload);
    const stitched = stitchResearchContext(payload);
    const explicitContext = readStringOption(parsed, "context");

    context = [stitched, explicitContext].filter(Boolean).join("\n\n") || undefined;
    title = readStringOption(parsed, "title") ?? mapped.title;
    datetime = readStringOption(parsed, "date") ?? mapped.datetime;
    city = readStringOption(parsed, "city") ?? mapped.city;
    venue = readStringOption(parsed, "venue") ?? mapped.venue;
    venuePlaceId = readStringOption(parsed, "google-place-id") ?? mapped.venuePlaceId;
    urls = readStringArrayOption(parsed, "urls") ?? mapped.urls;
    ticketUrl = readStringOption(parsed, "ticket-url") ?? mapped.ticketUrl;
  } else {
    context = buildExtraContext({
      context: readStringOption(parsed, "context"),
      performers: readStringArrayOption(parsed, "performers"),
      genre: readStringOption(parsed, "genre"),
      socials: readStringArrayOption(parsed, "socials"),
      organizer: readStringOption(parsed, "organizer"),
      price: readStringOption(parsed, "price"),
    }) || undefined;
    title = readStringOption(parsed, "title");
    datetime = readStringOption(parsed, "date");
    city = readStringOption(parsed, "city");
    venue = readStringOption(parsed, "venue");
    venuePlaceId = readStringOption(parsed, "google-place-id");
    urls = readStringArrayOption(parsed, "urls");
    ticketUrl = readStringOption(parsed, "ticket-url");
  }

  const result = await uploadPoster(apiUrl, token, {
    file,
    urls,
    city,
    venuePlaceId,
    context,
    ticketUrl,
    title,
    datetime,
    venue,
    extraMedia: readStringArrayOption(parsed, "extra-media"),
    dryRun,
  });

  if ("dry_run" in result) {
    stdout.write(`Dry run passed: ${result.file} (${result.extra_media_count} extra media)\n`);
    return;
  }

  printIngestResult(result);
}

function buildExtraContext(args: {
  context?: string;
  performers?: string[];
  genre?: string;
  socials?: string[];
  organizer?: string;
  price?: string;
}): string {
  const parts: string[] = [];

  if (args.context?.trim()) {
    parts.push(args.context.trim());
  }
  if (args.performers?.length) {
    parts.push(`Performers: ${args.performers.join(", ")}`);
  }
  if (args.genre?.trim()) {
    parts.push(`Genre: ${args.genre.trim()}`);
  }
  if (args.organizer?.trim()) {
    parts.push(`Organizer: ${args.organizer.trim()}`);
  }
  if (args.price?.trim()) {
    parts.push(`Price: ${args.price.trim()}`);
  }
  if (args.socials?.length) {
    parts.push(`Socials: ${args.socials.join(", ")}`);
  }

  return parts.join("\n");
}

function printIngestResult(result: UploadPosterResult): void {
  stdout.write(`${result.message}\n`);
  if (result.run_id) {
    stdout.write(`Run ID: ${result.run_id}\n`);
  }
  if (result.event_url) {
    stdout.write(`Event: ${result.event_url}\n`);
  }
  if (result.is_duplicate && result.existing_event_url) {
    stdout.write(`Duplicate of: ${result.existing_event_url}\n`);
  }
}

async function runSearch(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(searchHelp());
    return;
  }

  const query = parsed.positionals.join(" ").trim();
  if (!query) {
    throw new Error("Search query is required. Run `lp search --help` for usage.");
  }

  const apiUrl = await resolveApiUrl();
  const result = await searchCliEvents(apiUrl, {
    query,
    city: readStringOption(parsed, "city"),
    time_intent: readDateFilterOption(parsed),
    timezone: readStringOption(parsed, "tz"),
    limit: readNumberOption(parsed, "limit") ?? 10,
    cursor: readNumberOption(parsed, "cursor") ?? 0,
  });

  if (result.results.length === 0) {
    stdout.write("No events found.\n");
    return;
  }

  for (const card of result.results) {
    printSearchCard(card);
  }

  if (result.next_cursor !== null) {
    stdout.write(`\n(more results: lp search "${query}" --cursor ${result.next_cursor})\n`);
  }
}

function printSearchCard(card: SearchEventCard): void {
  const parts = [card.title ?? "Untitled"];
  if (card.event_datetime) {
    parts.push(card.event_datetime);
  }
  if (card.venue_name && card.venue_city) {
    parts.push(`${card.venue_name}, ${card.venue_city}`);
  } else if (card.location) {
    parts.push(card.location);
  }
  stdout.write(`${parts.join(" — ")}\n`);
  stdout.write(`  ${card.frontend_url}\n`);
}

async function resolveLoginToken(explicitToken?: string): Promise<string> {
  if (explicitToken?.trim()) {
    return explicitToken.trim();
  }

  if (!stdin.isTTY || !stdout.isTTY) {
    throw new Error(
      `No token provided. Visit https://localpulse.nl/mcp-api and rerun with --token, or set LP_TOKEN. Credentials path: ${getCredentialsPath()}`,
    );
  }

  stdout.write("Create or copy a token from https://localpulse.nl/mcp-api\n");
  const readline = createInterface({ input: stdin, output: stdout });
  try {
    const token = await readline.question("Paste token: ");
    if (!token.trim()) {
      throw new Error("Token is required.");
    }
    return token.trim();
  } finally {
    readline.close();
  }
}

function readDateFilterOption(
  parsed: ReturnType<typeof parseArgv>,
): "today" | "weekend" | undefined {
  const value = readStringOption(parsed, "date");
  if (!value) {
    return undefined;
  }
  if (value === "today" || value === "weekend") {
    return value;
  }
  throw new Error("`--date` must be `today` or `weekend`.");
}

function rootHelp(): string {
  return `Usage: lp <command> [options]

Commands:
  ingest   Ingest an event poster into Local Pulse
  search   Search existing events
  auth     Login and logout

Options:
  --help     Show help
  --version  Show version

Environment:
  LP_TOKEN    Override stored auth token
  LP_API_URL  Override API base URL (default: https://localpulse.nl)
`;
}

function authHelp(): string {
  return `Usage: lp auth <command>

Commands:
  login    Authenticate with a Local Pulse CLI token
  logout   Remove stored credentials

Run \`lp auth login --help\` for login options.
`;
}

function authLoginHelp(): string {
  return `Usage: lp auth login [--token <token>]

Options:
  --token <token>        Local Pulse CLI token
  --api-url <url>        Override API base URL
  --help                 Show this help

Without --token, prompts interactively (visit https://localpulse.nl/mcp-api to create a token).
`;
}

function ingestHelp(): string {
  return `Usage: lp ingest <file> [options]

Ingest an event poster into Local Pulse. The flags describe the event —
fill in as many as you can for best enrichment quality.

Arguments:
  file                    Path to primary poster image (JPEG, PNG, WebP)

Research (structured input):
  --research <file|->     JSON research payload with entity relationships
  --generate-skeleton     Print an empty research template and exit

  When --research is provided, the structured payload maps directly to
  upload fields and produces richer extra_context. Direct flags (--title,
  --city, etc.) override research values when both are present.

Event metadata:
  --title <text>          Event title
  --date <iso8601>        Event date and time (e.g. "2026-03-14T22:00")
  --genre <text>          Music genre or event type (e.g. "techno", "jazz")
  --price <text>          Ticket price info (e.g. "€15-25", "Free")

Source URLs:
  --urls <url>...         Event page and source URLs (multiple values)
  --ticket-url <url>      Ticketing / purchase URL

Location:
  --city <text>           City name (e.g. "Amsterdam")
  --venue <text>          Venue name (e.g. "Shelter Amsterdam")
  --google-place-id <id>  Google Places ID for the venue (skips venue matching)

Lineup & credits (flat flags, mutually exclusive with --research):
  --performers <name>...  Artists or DJs on the lineup (e.g. "DJ Nobu" "Objekt")
  --organizer <text>      Promoter or collective behind the event
  --socials <url>...      Instagram, RA, or other profile URLs for artists/venue

Extra:
  --context <text>        Anything else useful (e.g. "Two rooms, main opens at 22:00")
  --extra-media <file>... Up to 2 additional poster or flyer images
  --dry-run               Check that all inputs are valid without uploading

Options:
  --help                  Show this help
`;
}

function searchHelp(): string {
  return `Usage: lp search <query> [options]

Search existing events on Local Pulse.

Arguments:
  query                 Free-text search query

Options:
  --city <text>         Filter by city
  --date <today|weekend> Time intent filter
  --tz <timezone>       IANA timezone (requires --date)
  --limit <n>           Results per page (1-25, default 10)
  --cursor <n>          Pagination offset
  --help                Show this help
`;
}
