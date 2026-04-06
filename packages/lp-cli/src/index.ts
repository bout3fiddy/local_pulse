#!/usr/bin/env bun
import { createInterface } from "node:readline/promises";
import { stdin, stdout } from "node:process";

import { hasOption, parseArgv, readNumberOption, readStringArrayOption, readStringOption } from "./lib/argv";
import { requireToken } from "./lib/auth";
import { toFrontendBaseUrl } from "./lib/api-url";
import { fetchDrafts, fetchEditable, patchEntity, patchEvent, searchCliEvents } from "./lib/cli-read-client";
import { DRAFT_STATUSES } from "./lib/cli-read-types";
import type { DraftListItem, DraftStatus, EditableEntity, EditableResult, SearchEventCard } from "./lib/cli-read-types";
import {
  deleteCredentials,
  getCredentialsPath,
  getDefaultApiUrl,
  resolveApiUrl,
  resolveToken,
} from "./lib/credentials";
import { loginWithToken } from "./lib/login";
import { exitCodeForError, printError } from "./lib/output";
import { type AuditResult, auditResearchPayload, formatAuditFindings } from "./lib/research-audit";
import { readResearchPayload } from "./lib/research-reader";
import {
  generateResearchSkeleton,
  mapResearchToUploadFields,
  stitchResearchContext,
} from "./lib/research-schema";
import { isLikelyCliToken } from "./lib/token";
import type { ResearchPayload } from "./lib/research-schema";
import {
  type UploadPosterResult,
  type UploadDryRunResult,
  type DraftResult,
  uploadPoster,
  createDraft,
  verifyCliToken,
} from "./lib/upload-client";
import packageJson from "../package.json";

const VERSION = packageJson.version;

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
      case "drafts":
        await runDrafts(parsed);
        break;
      case "edit":
        await runEdit(parsed);
        break;
      default:
        throw new Error(`Unknown command: ${command}. Run \`localpulse --help\` for usage.`);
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
  if (!subcommand || !["login", "logout", "status"].includes(subcommand)) {
    throw new Error("Usage: localpulse auth <login|logout|status>. Run `localpulse auth --help` for details.");
  }

  if (subcommand === "login") {
    await runAuthLogin(parsed);
  } else if (subcommand === "status") {
    await runAuthStatus(parsed);
  } else {
    await runAuthLogout(parsed);
  }
}

async function runAuthLogin(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(authLoginHelp());
    return;
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = readStringOption(parsed, "api-url")?.trim() || getDefaultApiUrl();
  const token = await resolveLoginToken(readStringOption(parsed, "token"));
  if (!isLikelyCliToken(token)) {
    throw new Error("Invalid token format. Expected lp_cli_<uuid>_<secret> or lp_mcp_<uuid>_<secret>.");
  }

  const result = await loginWithToken(apiUrl, token);
  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ authenticated: true, credentials_path: result.credentials_path })}\n`);
  } else {
    stdout.write(`Authenticated. Credentials saved to ${result.credentials_path}\n`);
  }
}

async function runAuthLogout(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  const jsonOutput = hasOption(parsed, "json");
  const deleted = await deleteCredentials();
  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ logged_out: deleted })}\n`);
  } else if (deleted) {
    stdout.write("Logged out. Credentials removed.\n");
  } else {
    stdout.write("No credentials found.\n");
  }
}

async function runAuthStatus(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  const jsonOutput = hasOption(parsed, "json");
  const token = await resolveToken();
  const apiUrl = await resolveApiUrl();
  const credentialsPath = getCredentialsPath();
  const source = process.env.LP_TOKEN?.trim() ? "LP_TOKEN" : credentialsPath;

  if (!token) {
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ authenticated: false, source: null, reason: "no_token" })}\n`);
    } else {
      stdout.write("Not authenticated. Run `localpulse auth login` or set LP_TOKEN.\n");
    }
    process.exitCode = 1;
    return;
  }

  try {
    const result = await verifyCliToken(apiUrl, token);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ authenticated: true, email: result.email, api_url: apiUrl, source })}\n`);
    } else {
      stdout.write(`Authenticated as ${result.email}\n`);
      stdout.write(`  API:         ${apiUrl}\n`);
      stdout.write(`  Credentials: ${source}\n`);
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : "Token verification failed";
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ authenticated: false, api_url: apiUrl, source, error: message })}\n`);
    } else {
      stdout.write(`Authentication failed: ${message}\n`);
      stdout.write(`  API:         ${apiUrl}\n`);
      stdout.write(`  Credentials: ${source}\n`);
    }
    process.exitCode = 1;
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
    throw new Error("Usage: localpulse ingest <file> --research <payload.json>. Run `localpulse ingest --help` for details.");
  }

  const file = parsed.positionals[0];
  const researchPath = readStringOption(parsed, "research");

  if (!researchPath) {
    throw new Error("--research <file|-> is required. Run `localpulse ingest --generate-skeleton` for the expected format.");
  }

  const payload = await readResearchPayload(researchPath);
  const jsonOutput = hasOption(parsed, "json");
  const dryRun = hasOption(parsed, "dry-run");

  const mapped = mapResearchToUploadFields(payload);
  const uploadFields = {
    urls: readStringArrayOption(parsed, "urls") ?? mapped.urls,
    city: readStringOption(parsed, "city") ?? mapped.city,
    venuePlaceId: readStringOption(parsed, "google-place-id") ?? mapped.venuePlaceId,
    ticketUrl: readStringOption(parsed, "ticket-url") ?? mapped.ticketUrl,
    title: readStringOption(parsed, "title") ?? mapped.title,
    datetime: readStringOption(parsed, "date") ?? mapped.datetime,
    venue: readStringOption(parsed, "venue") ?? mapped.venue,
  };

  const audit = auditResearchPayload(payload);

  if (dryRun) {
    const result = {
      dry_run: true as const,
      valid: audit.pass,
      file,
      extra_media_count: readStringArrayOption(parsed, "extra-media")?.length ?? 0,
      api_url: (await resolveApiUrl()),
    };
    if (jsonOutput) {
      stdout.write(`${JSON.stringify(buildDryRunJsonResult(payload, uploadFields, result, audit))}\n`);
    } else {
      stdout.write(formatDryRunSummary(payload, uploadFields, result, audit));
    }
    if (!audit.pass) process.exitCode = 1;
    return;
  }

  if (!audit.pass) {
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ audit_failed: true, findings: audit.findings })}\n`);
    } else {
      process.stderr.write(formatAuditFindings(audit.findings));
    }
    process.exitCode = 1;
    return;
  }

  const stitched = stitchResearchContext(payload);
  const explicitContext = readStringOption(parsed, "context");
  const context = [stitched, explicitContext].filter(Boolean).join("\n\n") || undefined;

  const apiUrl = await resolveApiUrl();
  const force = hasOption(parsed, "force");
  const token = await requireToken();

  const uploadOptions = {
    file,
    ...uploadFields,
    context,
    extraMedia: readStringArrayOption(parsed, "extra-media"),
  };

  if (force) {
    const result = await uploadPoster(apiUrl, token, uploadOptions);
    if (!("dry_run" in result)) {
      if (jsonOutput) {
        stdout.write(`${JSON.stringify(result)}\n`);
      } else {
        printIngestResult(result);
      }
    }
    return;
  }

  // Default: draft flow — create draft then submit to ingestion pipeline
  const draft = await runDraftIngest(apiUrl, token, file, uploadOptions);
  process.stderr.write("Submitting to ingestion pipeline...\n");
  const result = await uploadPoster(apiUrl, token, { ...uploadOptions, draftId: draft.id }) as UploadPosterResult;
  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ draft_id: draft.id, ...result })}\n`);
  } else {
    printIngestResult(result);
    const baseUrl = toFrontendBaseUrl(apiUrl);
    stdout.write(`Draft: ${baseUrl}/publish/edit/${draft.id}\n`);
  }
}

async function validateFilePaths(primaryFile: string, extraMedia?: string[]): Promise<void> {
  const { access } = await import("node:fs/promises");

  if (extraMedia && extraMedia.length > 2) {
    throw new Error("`--extra-media` supports at most 2 files.");
  }

  const checkFile = async (path: string, label: string) => {
    try { await access(path); } catch { throw new Error(`File not found: ${path} (${label})`); }
  };

  await checkFile(primaryFile, "file");
  for (const [i, p] of (extraMedia ?? []).entries()) {
    await checkFile(p, `extra-media[${i}]`);
  }
}

async function runDraftIngest(
  apiUrl: string,
  token: string,
  primaryFile: string,
  options: Pick<import("./lib/upload-client").IngestUploadOptions, "extraMedia" | "urls" | "city" | "venuePlaceId" | "context" | "ticketUrl" | "title" | "datetime" | "venue">,
): Promise<DraftResult> {
  await validateFilePaths(primaryFile, options.extraMedia);

  process.stderr.write("Creating draft...\n");
  const draft = await createDraft(apiUrl, token, options);
  process.stderr.write(`Draft created: ${draft.id}\n`);

  return draft;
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

type DryRunUploadOptions = {
  title?: string;
  datetime?: string;
  venue?: string;
  city?: string;
  venuePlaceId?: string;
  urls?: string[];
  ticketUrl?: string;
};

function formatDryRunSummary(
  payload: ResearchPayload,
  opts: DryRunUploadOptions,
  result: UploadDryRunResult,
  audit: AuditResult,
): string {
  const header = audit.pass
    ? `Dry run passed: ${result.file} (${result.extra_media_count} extra media)`
    : `Dry run failed: ${result.file} (${audit.findings.length} issue${audit.findings.length === 1 ? "" : "s"})`;

  const lines: string[] = [header];

  if (opts.title) lines.push(`  Title:     ${opts.title}`);
  if (opts.datetime) lines.push(`  Date:      ${opts.datetime}`);

  if (opts.venue) {
    let venueStr = opts.venue;
    if (opts.city) venueStr += ` (${opts.city})`;
    if (opts.venuePlaceId) venueStr += ` [${opts.venuePlaceId}]`;
    lines.push(`  Venue:     ${venueStr}`);
  }

  if (payload.featured?.length) {
    lines.push(`  Featured:  ${payload.featured.length}`);
    for (const p of payload.featured) {
      const socialsCount = p.socials?.length ?? 0;
      const contextWords = p.context?.trim() ? p.context.trim().split(/\s+/).length : 0;
      lines.push(`    ${p.name} — ${socialsCount} socials, ${contextWords}w context`);
    }
  }

  if (payload.organizer?.name) {
    lines.push(`  Organizer: ${payload.organizer.name}`);
  }

  if (opts.urls?.length) {
    lines.push(`  URLs:      ${opts.urls.length} source(s)`);
  }

  if (opts.ticketUrl) lines.push(`  Ticket:    ${opts.ticketUrl}`);

  if (audit.pass) {
    lines.push("  Audit:     passed (0 issues)");
  } else {
    lines.push("");
    lines.push(formatAuditFindings(audit.findings));
  }

  lines.push("");
  return lines.join("\n");
}

function buildDryRunJsonResult(
  payload: ResearchPayload,
  opts: DryRunUploadOptions,
  result: UploadDryRunResult,
  audit: AuditResult,
): Record<string, unknown> {
  return {
    ...result,
    parsed: {
      title: opts.title ?? null,
      datetime: opts.datetime ?? null,
      venue: opts.venue ?? null,
      city: opts.city ?? null,
      venue_place_id: opts.venuePlaceId ?? null,
      featured_count: payload.featured?.length ?? 0,
      featured: payload.featured?.map((p) => ({
        name: p.name,
        socials_count: p.socials?.length ?? 0,
        context_words: p.context?.trim() ? p.context.trim().split(/\s+/).length : 0,
      })) ?? [],
      organizer: payload.organizer?.name ?? null,
      urls_count: opts.urls?.length ?? 0,
      ticket_url: opts.ticketUrl ?? null,
    },
    audit: {
      pass: audit.pass,
      issues: audit.findings.length,
      ...(audit.findings.length ? { findings: audit.findings } : {}),
    },
  };
}

async function runSearch(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(searchHelp());
    return;
  }

  const query = parsed.positionals.join(" ").trim();
  if (!query) {
    throw new Error("Search query is required.\n  localpulse search \"amsterdam\"\n  localpulse search --help");
  }

  const jsonOutput = hasOption(parsed, "json");
  const allEvents = hasOption(parsed, "all");
  const dateFilter = readDateFilterOption(parsed);
  const time_intent = allEvents ? undefined : (dateFilter ?? "upcoming");

  const apiUrl = await resolveApiUrl();
  const result = await searchCliEvents(apiUrl, {
    query,
    city: readStringOption(parsed, "city"),
    time_intent,
    timezone: readStringOption(parsed, "tz"),
    limit: readNumberOption(parsed, "limit") ?? 10,
    cursor: readNumberOption(parsed, "cursor") ?? 0,
  });

  if (jsonOutput) {
    stdout.write(`${JSON.stringify(result, null, 2)}\n`);
    return;
  }

  if (result.results.length === 0) {
    stdout.write("No events found.\n");
    return;
  }

  for (const card of result.results) {
    printSearchCard(card);
  }

  if (result.next_cursor !== null) {
    stdout.write(`\n(more results: localpulse search "${query}" --cursor ${result.next_cursor})\n`);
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

const VALID_DRAFT_STATUSES: ReadonlySet<string> = new Set<DraftStatus>(DRAFT_STATUSES);

function countByStatus(drafts: DraftListItem[]): Record<DraftStatus, number> {
  const counts: Record<DraftStatus, number> = { uploading: 0, processing: 0, ready: 0, failed: 0 };
  for (const d of drafts) counts[d.status]++;
  return counts;
}

async function runDrafts(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsHelp());
    return;
  }

  const jsonOutput = hasOption(parsed, "json");
  const statusFilter = readStringOption(parsed, "status");

  if (statusFilter && !VALID_DRAFT_STATUSES.has(statusFilter)) {
    throw new Error(
      `\`--status\` must be \`uploading\`, \`processing\`, \`ready\`, or \`failed\`.\n  localpulse drafts --status failed`,
    );
  }

  const apiUrl = await resolveApiUrl();
  const token = await requireToken();
  const drafts = await fetchDrafts(apiUrl, token, statusFilter as DraftStatus | undefined);
  const counts = countByStatus(drafts);

  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ total: drafts.length, counts, drafts }, null, 2)}\n`);
    return;
  }

  if (drafts.length === 0) {
    stdout.write("No drafts.\n");
    return;
  }

  const summary = Object.entries(counts).filter(([, n]) => n > 0).map(([s, n]) => `${n} ${s}`).join(", ");
  stdout.write(`Drafts: ${drafts.length} total (${summary})\n\n`);

  const baseUrl = toFrontendBaseUrl(apiUrl);
  for (const draft of drafts) {
    printDraftListItem(draft, baseUrl);
  }
}

function printDraftListItem(draft: DraftListItem, baseUrl: string): void {
  const title = draft.metadata?.event_title ? `"${draft.metadata.event_title}"` : "";
  const status = draft.status.padEnd(10);
  stdout.write(`${draft.id}  ${status}  ${draft.updated_at}  ${title}\n`);
  if (draft.status === "failed" && draft.error_message) {
    stdout.write(`  Error: ${draft.error_message}\n`);
  }
  stdout.write(`  ${baseUrl}/publish/edit/${draft.id}\n`);
}

// ---------------------------------------------------------------------------
// edit command
// ---------------------------------------------------------------------------

async function runEdit(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(editHelp());
    return;
  }

  const subcommand = parsed.positionals[0];

  if (!subcommand) {
    throw new Error("Usage: localpulse edit <poster_id> [options]. Run `localpulse edit --help` for details.");
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = await resolveApiUrl();
  const token = await requireToken();
  const posterId = subcommand;

  // If --set is present, this is an update; otherwise show editable fields
  const setValues = readStringArrayOption(parsed, "set");
  const entityId = readStringOption(parsed, "entity");

  if (setValues && setValues.length > 0) {
    const fields = parseSetFlags(setValues);

    if (entityId) {
      const result = await patchEntity(apiUrl, token, posterId, entityId, fields);
      if (jsonOutput) {
        stdout.write(`${JSON.stringify(result, null, 2)}\n`);
      } else {
        stdout.write(`Entity ${entityId} updated.\n`);
      }
    } else {
      const result = await patchEvent(apiUrl, token, posterId, fields);
      if (jsonOutput) {
        stdout.write(`${JSON.stringify(result, null, 2)}\n`);
      } else {
        stdout.write("Event updated.\n");
      }
    }
    return;
  }

  // Default: show editable fields
  const editable = await fetchEditable(apiUrl, token, posterId);
  if (jsonOutput) {
    stdout.write(`${JSON.stringify(editable, null, 2)}\n`);
    return;
  }
  printEditable(editable);
}

function parseSetFlags(pairs: string[]): Record<string, unknown> {
  const fields: Record<string, unknown> = {};
  for (const pair of pairs) {
    const eqIdx = pair.indexOf("=");
    if (eqIdx === -1) {
      throw new Error(`Invalid --set format: "${pair}". Expected key=value (e.g. --set title="New Title").`);
    }
    const key = pair.slice(0, eqIdx).trim();
    const rawValue = pair.slice(eqIdx + 1);
    if (!key) {
      throw new Error(`Empty key in --set: "${pair}".`);
    }
    fields[key] = parseFieldValue(rawValue);
  }
  return fields;
}

function parseFieldValue(raw: string): unknown {
  // Boolean
  if (raw === "true") return true;
  if (raw === "false") return false;
  // Null
  if (raw === "null") return null;
  // JSON array or object
  if ((raw.startsWith("[") && raw.endsWith("]")) || (raw.startsWith("{") && raw.endsWith("}"))) {
    try { return JSON.parse(raw); } catch { /* fall through to string */ }
  }
  // String (default)
  return raw;
}

function printEditable(editable: EditableResult): void {
  const { event, entities, media } = editable;

  stdout.write(`Event: ${event.title ?? "(no title)"}\n`);
  stdout.write(`Poster: ${editable.poster_id}\n\n`);

  stdout.write("Event fields:\n");
  const fieldOrder: (keyof typeof event)[] = [
    "title", "description", "event_datetime", "event_datetimes",
    "location", "venue_city", "ticketing_url", "pricing",
    "is_cancelled", "is_sold_out", "is_postponed",
    "event_type", "overall_theme",
    "atmosphere_tags", "genre_tags", "vibe_tags", "type_tags",
    "lineup_text", "description_paragraphs", "embed_urls",
  ];
  for (const key of fieldOrder) {
    const value = event[key];
    if (value === null || value === undefined) continue;
    const display = Array.isArray(value) ? JSON.stringify(value) :
      typeof value === "object" ? JSON.stringify(value) : String(value);
    // Truncate long values for readability
    const truncated = display.length > 120 ? `${display.slice(0, 117)}...` : display;
    stdout.write(`  ${key}: ${truncated}\n`);
  }

  if (entities.length > 0) {
    stdout.write("\nEntities:\n");
    for (const entity of entities) {
      const role = entity.event_role ? ` (${entity.event_role})` : "";
      stdout.write(`  ${entity.entity_id}  ${entity.name}${role}  [${entity.entity_type}]\n`);
    }
  }

  if (media.length > 0) {
    stdout.write("\nMedia:\n");
    for (const item of media) {
      const primary = item.is_primary ? " [primary]" : "";
      stdout.write(`  ${item.id}  ${item.media_type}${primary}\n`);
    }
  }

  stdout.write("\nTo update, use --set:\n");
  stdout.write(`  localpulse edit ${editable.poster_id} --set title="New Title"\n`);
  stdout.write(`  localpulse edit ${editable.poster_id} --set is_sold_out=true\n`);
  stdout.write(`  localpulse edit ${editable.poster_id} --set 'genre_tags=["techno","house"]'\n`);
  if (entities.length > 0) {
    const first = entities[0];
    stdout.write(`  localpulse edit ${editable.poster_id} --entity ${first.entity_id} --set event_role="headliner"\n`);
  }
}

async function resolveLoginToken(explicitToken?: string): Promise<string> {
  if (explicitToken?.trim()) {
    return explicitToken.trim();
  }

  if (!stdin.isTTY || !stdout.isTTY) {
    throw new Error(
      `No token provided. Visit https://localpulse.nl/dev and rerun with --token, or set LP_TOKEN. Credentials path: ${getCredentialsPath()}`,
    );
  }

  stdout.write("Create or copy a token from https://localpulse.nl/dev\n");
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
): "today" | "weekend" | "upcoming" | undefined {
  const value = readStringOption(parsed, "date");
  if (!value) {
    return undefined;
  }
  if (value === "today" || value === "weekend" || value === "upcoming") {
    return value;
  }
  throw new Error("`--date` must be `today`, `weekend`, or `upcoming`.\n  localpulse search \"amsterdam\" --date today --tz Europe/Amsterdam");
}

function rootHelp(): string {
  return `Usage: localpulse <command> [options]

Commands:
  ingest   Ingest an event poster into Local Pulse
  search   Search upcoming events
  drafts   List your submission drafts
  edit     View and update published event fields
  auth     Login and logout

Options:
  --help     Show help
  --version  Show version
  --json     Output structured JSON (supported by all commands)

Environment:
  LP_TOKEN    Override stored auth token
  LP_API_URL  Override API base URL (default: https://localpulse.nl)

Quick start:
  localpulse auth login --token <token>
  localpulse search "amsterdam"
  localpulse ingest poster.jpg --research data.json
  localpulse edit <poster_id>
  localpulse edit <poster_id> --set title="New Title"
`;
}

function authHelp(): string {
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

function authLoginHelp(): string {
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

function ingestHelp(): string {
  return `Usage: localpulse ingest <file> --research <payload.json> [options]

Ingest an event poster into Local Pulse. By default, creates a draft that
can be reviewed on the publish dashboard before processing. Use --force
to bypass drafts and submit directly to the ingestion pipeline.

Arguments:
  file                    Path to primary poster image (JPEG, PNG, WebP)

Research payload:
  --research <file|->     JSON research payload (required)
  --generate-skeleton     Print an example research template and exit

  The payload is JSON with five top-level sections. All are optional,
  but richer research produces much better event listings.

  Research guidance:
  The source URL is a starting point, not the finish line. After extracting
  what the page provides, use Instagram graph traversal and web search to
  fill gaps. Do NOT guess or fabricate profile URLs — verify every link.

  Entity discovery (preferred order):
  1. Find the venue or organizer's Instagram profile first.
  2. Browse their recent posts or Reels for the event announcement.
  3. Check who is tagged in that post — these are verified performer handles.
  4. Also check the caption for @mentions, #hashtags, and links.
  5. OPEN each tagged profile in the browser. Extract every link from their bio
     (website, Spotify, Bandcamp, YouTube, SoundCloud). This is how you populate
     featured[].socials[] and featured[].context. Do NOT just find the URL — visit it.
  6. Check the venue's Tagged tab for posts where others tag the venue —
     artists promoting the event often tag the venue and each other.

  Fallback research (when Instagram doesn't surface enough):
  - Search "{name}" to find their website and background.
  - Search Google Maps for "{venue} {city}" and extract the google_place_id.
  - Search for the event on RA, Facebook, or the venue's own website.

  Every person mentioned on the event page or tagged in the Instagram post
  should appear in featured[] with a type that fits (chef, DJ, host…).

  Quality checklist (aim to fill as many as possible):
  ✓ Featured person socials: Instagram (verified via tags), website, and:
      - Musicians/DJs: Spotify, Bandcamp, SoundCloud, RA
      - Other types (chefs, hosts, speakers): personal website is usually enough
  ✓ Featured person context: pull from Instagram bio — genre, notable work, links
  ✓ Organizer socials: Instagram, website, RA promoter page
  ✓ Venue google_place_id (search Google Maps → share → extract place ID)
  ✓ Multiple event.urls: venue page, RA, Facebook event, artist page
  ✓ Embed URLs in context: Spotify album/track links, YouTube videos
  ✓ All featured people as separate entries (support acts, guest chefs, co-hosts)
  ✓ Discover unlisted performers via Instagram tags (support acts, guest hosts)

  featured[]              Who is featured (required, at least one)
    .name                 Full name (required per person)
    .type                 Their role (required per person): "DJ", "chef", "band",
                          "host", "speaker", "visual artist", "cook"
    .genre                Style, genre, or cuisine: "techno", "jazz", "Kerala"
    .socials[]            Profile URLs (required per person): Instagram, RA,
                          Bandcamp, personal site
    .context              Bio and background (required per person): notable work,
                          affiliations, links from their profiles

  organizer               Who is putting on the event
    .name                 Collective, promoter, or brand name (required)
    .socials[]            Profile URLs (required)
    .context              History, reputation, previous events, affiliation

  venue                   Where the event happens
    .name                 Venue name (required)
    .city                 City name (required)
    .google_place_id      Google Places ID (required); search Google Maps for
                          "{venue} {city}" and extract place ID from share URL
    .context              Capacity, room layout, vibe, accessibility, location tips

  event                   What the event is
    .title                Event name (required)
    .date                 ISO 8601 datetime (required), e.g. "2026-03-14T22:00:00+01:00"
    .type                 Kind of event (required): "club night", "festival",
                          "exhibition", "workshop", "concert", "open air",
                          "listening session", "pop-up dinner", "food event",
                          "tasting", "market"
    .price                Ticket price info: "€15-25", "Free", "Sold out"
    .urls[]               Scrapeable source pages (required, 1+): venue page, artist
                          site, event listing. These get scraped for enrichment —
                          use publicly accessible, content-rich pages. NOT ticket URLs.
    .ticket_url           Ticketing/purchase URL only (required unless price is "Free");
                          do NOT duplicate in event.urls
    .context              Schedule, door policy, age restrictions, special notes

  context                 Anything that doesn't fit above: background on the
                          scene, cross-references to other events, corrections

  Run \`localpulse ingest --generate-skeleton\` for a complete example.

Override fields (take precedence over research values):
  --title <text>          Override event title
  --date <iso8601>        Override event date/time
  --city <text>           Override city
  --venue <text>          Override venue name
  --google-place-id <id>  Override Google Places ID
  --urls <url>...         Override source URLs
  --ticket-url <url>      Override ticketing URL
  --context <text>        Append extra context to research payload

Modes:
  --force                 Bypass draft and submit directly to ingestion
  --dry-run               Check that all inputs are valid without uploading

Extra:
  --extra-media <file>... Up to 2 additional poster or flyer images

Options:
  --json                  Output structured JSON
  --help                  Show this help

Examples:
  localpulse ingest --generate-skeleton > research.json
  localpulse ingest poster.jpg --research research.json
  localpulse ingest poster.jpg --research research.json --force
  localpulse ingest poster.jpg --research research.json --json
  cat research.json | localpulse ingest poster.jpg --research -
`;
}

function searchHelp(): string {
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

function editHelp(): string {
  return `Usage: localpulse edit <poster_id> [options]

View and update published event fields. Without --set, prints the current
editable values. With --set, applies partial updates to the event or entity.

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

Update entity fields:
  --entity <entity_id>    Target a specific entity (performer/venue)
  --set key=value         Set entity field (description, event_role, social_media)

Options:
  --json                  Output structured JSON
  --help                  Show this help

Event fields:
  title, description, event_datetime, event_datetimes, location,
  ticketing_url, pricing, is_cancelled, is_sold_out, is_postponed,
  atmosphere_tags, genre_tags, vibe_tags, type_tags, event_type,
  overall_theme, venue_city, lineup_text, embed_urls,
  description_paragraphs

Entity fields:
  description, event_role, social_media

Examples:
  # View editable fields
  localpulse edit abc-123

  # Update event title
  localpulse edit abc-123 --set title="Updated Event Name"

  # Mark as sold out
  localpulse edit abc-123 --set is_sold_out=true

  # Update multiple fields
  localpulse edit abc-123 --set title="New Name" --set is_cancelled=false

  # Set genre tags (JSON array)
  localpulse edit abc-123 --set 'genre_tags=["techno","house"]'

  # Update entity
  localpulse edit abc-123 --entity 42 --set event_role="headliner"

  # JSON output for programmatic use
  localpulse edit abc-123 --json
  localpulse edit abc-123 --set title="X" --json
`;
}

function draftsHelp(): string {
  return `Usage: localpulse drafts [options]

List your event submission drafts and their status.

Options:
  --status <uploading|processing|ready|failed>  Filter by status
  --json                Output structured JSON
  --help                Show this help

Examples:
  localpulse drafts
  localpulse drafts --status failed
  localpulse drafts --json
  localpulse drafts --json | jq '.counts'
`;
}
