import { createInterface } from "node:readline/promises";
import { stdin, stdout } from "node:process";

import { hasOption, parseArgv, readBooleanOption, readNumberOption, readStringArrayOption, readStringOption } from "./lib/argv";
import { requireToken } from "./lib/auth";
import { runBatchIngest } from "./lib/batch";
import {
  fetchCliDirectives,
  fetchCliEventDetail,
  fetchCliEventSummary,
  searchCliEvents,
} from "./lib/cli-read-client";
import {
  getCredentialsPath,
  getDefaultApiUrl,
  resolveApiUrl,
} from "./lib/credentials";
import { loginWithToken } from "./lib/login";
import { printError, printSuccess } from "./lib/output";
import { isLikelyMcpToken } from "./lib/token";
import {
  fetchRunStatus,
  type RunStatusResult,
  uploadPoster,
} from "./lib/upload-client";

const VERSION = "0.0.0";
const MAX_STATUS_OBSERVATIONS = 50;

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
      case "login":
        await runLogin(parsed);
        break;
      case "directives":
        await runDirectives(parsed);
        break;
      case "search":
        await runSearch(parsed);
        break;
      case "event":
        await runEvent(parsed);
        break;
      case "ingest":
        await runIngest(parsed);
        break;
      case "status":
        await runStatus(parsed);
        break;
      default:
        throw new Error(`Unknown command: ${command}`);
    }
  } catch (error) {
    printError(error, parsed);
    process.exitCode = 1;
  }
}

async function runLogin(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(loginHelp());
    return;
  }

  assertPositionals(parsed, 0, "lp login [--token <token>] [--api-url <url>]");
  const apiUrl = readStringOption(parsed, "api-url")?.trim() || getDefaultApiUrl();
  const token = await resolveLoginToken(readStringOption(parsed, "token"));
  if (!isLikelyMcpToken(token)) {
    throw new Error("Invalid token format. Expected lp_mcp_<uuid>_<secret>.");
  }

  printSuccess(await loginWithToken(apiUrl, token), parsed);
}

async function runDirectives(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(directivesHelp());
    return;
  }

  assertPositionals(parsed, 0, "lp directives");
  const apiUrl = await resolveApiUrl();
  printSuccess(await fetchCliDirectives(apiUrl), parsed);
}

async function runSearch(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(searchHelp());
    return;
  }

  const query = parsed.positionals.join(" ").trim();
  if (!query) {
    throw new Error("Search query is required.");
  }

  const apiUrl = await resolveApiUrl();
  printSuccess(
    await searchCliEvents(apiUrl, {
      query,
      city: readStringOption(parsed, "city"),
      time_intent: readTimeIntentOption(parsed),
      timezone: readStringOption(parsed, "tz"),
      limit: readNumberOption(parsed, "limit") ?? 10,
      cursor: readNumberOption(parsed, "cursor") ?? 0,
    }),
    parsed,
  );
}

async function runEvent(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(eventHelp());
    return;
  }

  assertPositionals(parsed, 1, "lp event <poster-id> [--summary] [--sections <list>]");
  const [posterId] = parsed.positionals;
  const apiUrl = await resolveApiUrl();
  const summary = readBooleanOption(parsed, "summary") ?? false;

  if (summary) {
    printSuccess(await fetchCliEventSummary(apiUrl, posterId), parsed);
    return;
  }

  const sections = readStringOption(parsed, "sections")
    ?.split(",")
    .map((value) => value.trim())
    .filter(Boolean);
  printSuccess(await fetchCliEventDetail(apiUrl, posterId, sections), parsed);
}

async function runIngest(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(ingestHelp());
    return;
  }

  if (parsed.positionals.length > 1) {
    throw new Error("Provide a single media file or use `--batch <manifest.jsonl>`.");
  }

  const apiUrl = await resolveApiUrl();
  const dryRun = readBooleanOption(parsed, "dry-run") ?? false;
  const token = dryRun ? "" : await requireToken();
  const batch = readStringOption(parsed, "batch");

  if (batch) {
    printSuccess(
      await runBatchIngest({
        apiUrl,
        token,
        manifestPath: batch,
        concurrency: readNumberOption(parsed, "concurrency") ?? 3,
        dryRun,
      }),
      parsed,
    );
    return;
  }

  const file = parsed.positionals[0];
  if (!file) {
    throw new Error("Provide a media file or use `--batch <manifest.jsonl>`.");
  }

  const result = await uploadPoster(apiUrl, token, {
    file,
    urls: readStringArrayOption(parsed, "url"),
    city: readStringOption(parsed, "city"),
    venuePlaceId: readStringOption(parsed, "venue-place-id"),
    context: readStringOption(parsed, "context"),
    ticketUrl: readStringOption(parsed, "ticket-url"),
    title: readStringOption(parsed, "title"),
    datetime: readStringOption(parsed, "datetime"),
    venue: readStringOption(parsed, "venue"),
    venueCity: readStringOption(parsed, "venue-city"),
    extraMedia: readStringArrayOption(parsed, "extra-media"),
    draftId: readStringOption(parsed, "draft-id"),
    primaryMediaType: readPrimaryMediaTypeOption(parsed),
    primarySortOrder: readNumberOption(parsed, "primary-sort-order"),
    dryRun,
  });

  printSuccess(
    {
      ...result,
      next:
        dryRun
          ? []
          : [
              ...("run_id" in result && typeof result.run_id === "string" ? [`lp status ${result.run_id}`] : []),
              ...("poster_id" in result && typeof result.poster_id === "string" ? [`lp event ${result.poster_id}`] : []),
            ],
    },
    parsed,
  );
}

async function runStatus(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(statusHelp());
    return;
  }

  assertPositionals(parsed, 1, "lp status <run-id> [--watch] [--poll-interval <seconds>]");
  const [runId] = parsed.positionals;
  const apiUrl = await resolveApiUrl();
  const token = await requireToken();
  const watch = readBooleanOption(parsed, "watch") ?? false;
  const pollInterval = readNumberOption(parsed, "poll-interval") ?? 5;
  const observations: RunStatusResult[] = [];

  while (true) {
    const result = await fetchRunStatus(apiUrl, token, runId);
    observations.push(result);
    if (observations.length > MAX_STATUS_OBSERVATIONS) {
      observations.shift();
    }

    if (!watch || result.terminal === true) {
      printSuccess(watch ? { ...result, observations } : result, parsed);
      return;
    }

    await sleep(pollInterval * 1000);
  }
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

function assertPositionals(
  parsed: ReturnType<typeof parseArgv>,
  expected: number,
  usage: string,
): void {
  if (parsed.positionals.length !== expected) {
    throw new Error(`Usage: ${usage}`);
  }
}

function readPrimaryMediaTypeOption(
  parsed: ReturnType<typeof parseArgv>,
): "image" | "video" | undefined {
  const value = readStringOption(parsed, "primary-media-type");
  if (!value) {
    return undefined;
  }
  if (value === "image" || value === "video") {
    return value;
  }
  throw new Error("`--primary-media-type` must be `image` or `video`.");
}

function readTimeIntentOption(
  parsed: ReturnType<typeof parseArgv>,
): "today" | "weekend" | undefined {
  const value = readStringOption(parsed, "time");
  if (!value) {
    return undefined;
  }
  if (value === "today" || value === "weekend") {
    return value;
  }
  throw new Error("`--time` must be `today` or `weekend`.");
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, milliseconds);
  });
}

function rootHelp(): string {
  return `lp - Local Pulse CLI

Usage:
  lp <command> [options]

Commands:
  login       Store a Local Pulse CLI token
  directives  Fetch ingest directives over the CLI REST surface
  search      Search Local Pulse events over the CLI REST surface
  event       Fetch event detail or summary over the CLI REST surface
  ingest      Upload a poster to the ingestion API
  status      Fetch ingest run status

Global options:
  -h, --help                 Show help
  --version                  Show version
  --format json              Render JSON output
  --filter-output <path>     Filter JSON output by key path
`;
}

function loginHelp(): string {
  return `Usage:
  lp login [--token <token>] [--api-url <url>]

Options:
  --token <token>            Local Pulse CLI token
  --api-url <url>            Override API base URL
  -h, --help                 Show help
`;
}

function directivesHelp(): string {
  return `Usage:
  lp directives

Options:
  -h, --help                 Show help
`;
}

function searchHelp(): string {
  return `Usage:
  lp search <query> [options]

Options:
  --city <city>              City filter
  --time <today|weekend>     Time intent
  --tz <timezone>            IANA timezone
  --limit <n>                Result limit
  --cursor <n>               Pagination cursor
  -h, --help                 Show help
`;
}

function eventHelp(): string {
  return `Usage:
  lp event <poster-id> [options]

Options:
  --summary                  Return compact summary payload
  --sections <csv>           Detail sections: event,poster,performers,venue,media,pulse_script,links
  -h, --help                 Show help
`;
}

function ingestHelp(): string {
  return `Usage:
  lp ingest [file] [options]

Options:
  --url <url>                        Repeatable source URL
  --city <city>                      Location hint
  --venue-place-id <id>              Google Places place ID
  --context <text>                   Extra enrichment context
  --ticket-url <url>                 Ticketing URL
  --title <title>                    Known event title
  --datetime <iso>                   Known event datetime
  --venue <name>                     Known venue name
  --venue-city <city>                Known venue city
  --extra-media <file>               Additional media file (repeatable)
  --draft-id <id>                    Existing draft id
  --primary-media-type <image|video> Primary media type
  --primary-sort-order <n>           Primary media sort order
  --batch <manifest.jsonl>           JSONL manifest path
  --concurrency <n>                  Batch concurrency
  --dry-run [true|false]             Validate inputs without uploading
  -h, --help                         Show help
`;
}

function statusHelp(): string {
  return `Usage:
  lp status <run-id> [options]

Options:
  --watch                            Poll until terminal
  --poll-interval <seconds>          Polling interval in seconds
  -h, --help                         Show help
`;
}
