#!/usr/bin/env bun
import { createInterface } from "node:readline/promises";
import { stdin, stdout } from "node:process";

import { hasOption, parseArgv, readNumberOption, readStringArrayOption, readStringOption } from "./lib/argv";
import { requireTokenForEnv } from "./lib/auth";
import { toFrontendBaseUrl } from "./lib/api-url";
import { fetchDrafts, fetchEditable, patchEvent, searchCliEvents } from "./lib/cli-read-client";
import { DRAFT_STATUSES } from "./lib/cli-read-types";
import type { DraftListItem, DraftStatus, EditableResult, SearchEventCard } from "./lib/cli-read-types";
import { deleteConfig, getConfigPath, loadConfig, resolveEnvContext, saveConfig, type ResolvedEnv } from "./lib/config";
import {
  deleteCredentials,
  getCredentialsPath,
  resolveToken,
} from "./lib/credentials";
import { auditEventDraftData, formatAuditFindings } from "./lib/event-draft-audit";
import { readEventDraftDataFile, validateEventDraftData, type EventDraftData } from "./lib/event-draft-data";
import { loginWithToken } from "./lib/login";
import { exitCodeForError, printError } from "./lib/output";
import { isLikelyCliToken } from "./lib/token";
import {
  CliApiError,
  createEventDraft,
  deleteDraft,
  detectMediaType,
  patchDraftEventData,
  publishDraft,
  uploadDraftMedia,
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
    if (command === "config") {
      await runConfig(parsed);
      return;
    }

    const env = await resolveEnvContext();

    switch (command) {
      case "auth":
        await runAuth(parsed, env);
        break;
      case "publish":
        await runPublish(parsed, env);
        break;
      case "search":
        await runSearch(parsed, env);
        break;
      case "drafts":
        await runDraftsRouter(parsed, env);
        break;
      case "edit":
        await runEdit(parsed, env);
        break;
      default:
        throw new Error(`Unknown command: ${command}. Run \`localpulse --help\` for usage.`);
    }
  } catch (error) {
    printError(error);
    process.exitCode = exitCodeForError(error);
  }
}

async function runAuth(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help") && parsed.positionals.length === 0) {
    stdout.write(authHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  if (!subcommand || !["login", "logout", "status"].includes(subcommand)) {
    throw new Error("Usage: localpulse auth <login|logout|status>. Run `localpulse auth --help` for details.");
  }

  if (subcommand === "login") {
    await runAuthLogin(parsed, env);
  } else if (subcommand === "status") {
    await runAuthStatus(parsed, env);
  } else {
    await runAuthLogout(parsed);
  }
}

async function runAuthLogin(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(authLoginHelp());
    return;
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = readStringOption(parsed, "api-url")?.trim() || env.api_url;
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

// ---------------------------------------------------------------------------
// config command
// ---------------------------------------------------------------------------

async function runConfig(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(configHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  const jsonOutput = hasOption(parsed, "json");

  if (!subcommand) {
    const config = await loadConfig();
    const env = await resolveEnvContext(config);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ config, resolved: { api_url: env.api_url, auth_optional: env.auth_optional } })}\n`);
    } else {
      stdout.write(`API URL: ${env.api_url}\n`);
      if (env.auth_optional) {
        stdout.write(`Auth:    not required (local server)\n`);
      }
      stdout.write(`Config:  ${getConfigPath()}\n`);
    }
    return;
  }

  if (subcommand === "set") {
    const key = parsed.positionals[1];
    const value = parsed.positionals[2];
    if (key !== "api-url" || !value?.trim()) {
      throw new Error("Usage: localpulse config set api-url <url>\n\nExample:\n  localpulse config set api-url http://localhost:8000");
    }
    const config = await loadConfig();
    config.api_url = value.trim();
    const path = await saveConfig(config);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ api_url: config.api_url, config_path: path })}\n`);
    } else {
      stdout.write(`API URL set to ${config.api_url}\n`);
      stdout.write(`Config saved to ${path}\n`);
    }
    return;
  }

  if (subcommand === "reset") {
    const deleted = await deleteConfig();
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ reset: deleted })}\n`);
    } else if (deleted) {
      stdout.write("Config reset to defaults.\n");
    } else {
      stdout.write("No config file found (already using defaults).\n");
    }
    return;
  }

  throw new Error(`Unknown config command: ${subcommand}. Run \`localpulse config --help\` for usage.`);
}

async function runAuthStatus(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  const jsonOutput = hasOption(parsed, "json");
  const token = await resolveToken();
  const apiUrl = env.api_url;
  const credentialsPath = getCredentialsPath();
  const source = process.env.LP_TOKEN?.trim() ? "LP_TOKEN" : credentialsPath;

  if (!token) {
    if (env.auth_optional) {
      if (jsonOutput) {
        stdout.write(`${JSON.stringify({ authenticated: false, auth_required: false, api_url: apiUrl })}\n`);
      } else {
        stdout.write(`Auth not required (local server at ${apiUrl}).\n`);
      }
      return;
    }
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

// ---------------------------------------------------------------------------
// Shared helper: validate + audit + upload (used by publish & drafts create)
// ---------------------------------------------------------------------------

type CreateAndUploadResult = {
  draftId: string;
  eventData: EventDraftData;
  apiUrl: string;
  token: string;
};

async function runCreateAndUpload(
  parsed: ReturnType<typeof parseArgv>,
  env: ResolvedEnv,
  opts: { commandName: "publish" | "drafts create"; auditBlocks: boolean; draftStatus?: string },
): Promise<CreateAndUploadResult | null> {
  if (parsed.positionals.length < 2) {
    throw new Error(
      `Usage: localpulse ${opts.commandName} <event.json> <poster.jpg> [extra1] [extra2]. Run \`localpulse ${opts.commandName} --help\` for details.`,
    );
  }
  if (parsed.positionals.length > 4) {
    throw new Error(`${opts.commandName} accepts at most one event JSON + 3 media files (1 primary + 2 extras).`);
  }

  const eventJsonPath = parsed.positionals[0];
  const primaryMedia = parsed.positionals[1];
  const extraMedia = parsed.positionals.slice(2);

  const jsonOutput = hasOption(parsed, "json");
  const dryRun = hasOption(parsed, "dry-run");
  const force = hasOption(parsed, "force");

  // Schema validation
  const rawPayload = await readEventDraftDataFile(eventJsonPath);
  const validation = validateEventDraftData(rawPayload);

  if (!validation.ok) {
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify({ valid: false, file: eventJsonPath, findings: validation.findings })}\n`,
      );
    } else {
      process.stderr.write(`Event JSON failed validation: ${eventJsonPath}\n`);
      for (const finding of validation.findings) {
        process.stderr.write(`  ${finding.field}: ${finding.message}\n`);
      }
    }
    process.exitCode = 1;
    return null;
  }

  const eventData = validation.data!;

  // Quality audit
  if (!force) {
    const audit = auditEventDraftData(eventData);
    if (audit.findings.length > 0) {
      if (jsonOutput) {
        stdout.write(`${JSON.stringify({ audit_pass: audit.pass, findings: audit.findings })}\n`);
      } else {
        process.stderr.write(formatAuditFindings(audit.findings));
      }
      if (!audit.pass && opts.auditBlocks) {
        if (!jsonOutput) {
          process.stderr.write(`Use --force to bypass the audit.\n`);
        }
        process.exitCode = 1;
        return null;
      }
    }
  }

  await validateMediaFilePaths(primaryMedia, extraMedia);

  if (dryRun) {
    const summary = {
      dry_run: true as const,
      valid: true,
      event_json: eventJsonPath,
      primary_media: primaryMedia,
      extra_media_count: extraMedia.length,
      title: eventData.title,
      venue: eventData.venue_name,
      api_url: env.api_url,
    };
    if (jsonOutput) {
      stdout.write(`${JSON.stringify(summary)}\n`);
    } else {
      stdout.write(`Dry run passed: ${eventJsonPath}\n`);
      stdout.write(`  Title:  ${summary.title}\n`);
      stdout.write(`  Venue:  ${summary.venue}\n`);
      stdout.write(`  Media:  ${primaryMedia}${extraMedia.length ? ` (+${extraMedia.length} extra)` : ""}\n`);
      stdout.write(`  API:    ${summary.api_url}\n`);
    }
    return null;
  }

  const apiUrl = env.api_url;
  const token = await requireTokenForEnv(env);

  process.stderr.write("Creating draft...\n");
  const draft = await createEventDraft(apiUrl, token);
  process.stderr.write(`Draft created: ${draft.id}\n`);

  try {
    const allMedia = [primaryMedia, ...extraMedia];
    for (const [index, mediaPath] of allMedia.entries()) {
      process.stderr.write(`Uploading media ${index + 1}/${allMedia.length}: ${mediaPath}\n`);
      await uploadDraftMedia(apiUrl, token, draft.id, mediaPath, {
        mediaType: detectMediaType(mediaPath),
        sortOrder: index,
        isPrimary: index === 0,
      });
    }

    process.stderr.write("Saving event data...\n");
    await patchDraftEventData(apiUrl, token, draft.id, eventData,
      opts.draftStatus ? { status: opts.draftStatus } : undefined);
  } catch (err) {
    process.stderr.write(`Upload failed, cleaning up draft ${draft.id}...\n`);
    try {
      await deleteDraft(apiUrl, token, draft.id);
      process.stderr.write("Draft cleaned up.\n");
    } catch {
      process.stderr.write("Warning: failed to clean up draft. It may remain in 'uploading' state.\n");
    }
    throw err;
  }

  return { draftId: draft.id, eventData, apiUrl, token };
}

// ---------------------------------------------------------------------------
// publish command
// ---------------------------------------------------------------------------

async function runPublish(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(publishHelp());
    return;
  }

  const result = await runCreateAndUpload(parsed, env, {
    commandName: "publish",
    auditBlocks: true,
  });
  if (!result) return;

  const jsonOutput = hasOption(parsed, "json");

  process.stderr.write("Publishing...\n");
  try {
    const publishResult = await publishDraft(result.apiUrl, result.token, result.draftId);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ draft_id: result.draftId, ...publishResult })}\n`);
    } else {
      stdout.write(`Published: ${publishResult.poster_id}\n`);
      const baseUrl = toFrontendBaseUrl(result.apiUrl);
      stdout.write(`Event: ${baseUrl}${publishResult.event_url}\n`);
      if (publishResult.is_duplicate) {
        stdout.write("(Duplicate of an existing event — server returned the canonical URL.)\n");
      }
    }
  } catch (error) {
    if (error instanceof CliApiError) {
      const detail = error.body && typeof error.body === "object" ? (error.body as Record<string, unknown>).detail : undefined;
      const detailObj = detail && typeof detail === "object" ? (detail as Record<string, unknown>) : undefined;
      if (error.httpStatus === 409 && detailObj?.details && typeof detailObj.details === "object") {
        const dup = detailObj.details as Record<string, unknown>;
        if (jsonOutput) {
          stdout.write(`${JSON.stringify({ duplicate: true, ...dup })}\n`);
        } else {
          stdout.write(`Duplicate event detected: poster_id=${dup.poster_id ?? "unknown"}\n`);
        }
        process.exitCode = 1;
        return;
      }
    }
    throw error;
  }
}

const MIN_MEDIA_FILE_SIZE = 100;

async function validateMediaFilePaths(primary: string, extras: string[]): Promise<void> {
  const { stat } = await import("node:fs/promises");
  if (extras.length > 2) {
    throw new Error("At most 2 extra media files allowed.");
  }
  const check = async (path: string, label: string) => {
    if (!path?.trim()) {
      throw new Error(`${label} path is empty`);
    }
    let info;
    try {
      info = await stat(path);
    } catch {
      throw new Error(`File not found: ${path} (${label})`);
    }
    if (info.size < MIN_MEDIA_FILE_SIZE) {
      throw new Error(`${label} file is too small (${info.size} bytes, minimum ${MIN_MEDIA_FILE_SIZE}): ${path}`);
    }
  };
  await check(primary, "poster");
  for (const [i, p] of extras.entries()) {
    await check(p, `extra-media[${i}]`);
  }
}

async function runSearch(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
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

  const apiUrl = env.api_url;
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

async function runDraftsRouter(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help") && parsed.positionals.length === 0) {
    stdout.write(draftsHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  if (subcommand === "list") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsList(parsed, env);
  } else if (subcommand === "create") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsCreate(parsed, env);
  } else {
    throw new Error(
      "Usage: localpulse drafts <list|create>. Run `localpulse drafts --help` for details.",
    );
  }
}

async function runDraftsList(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsListHelp());
    return;
  }

  const jsonOutput = hasOption(parsed, "json");
  const statusFilter = readStringOption(parsed, "status");

  if (statusFilter && !VALID_DRAFT_STATUSES.has(statusFilter)) {
    throw new Error(
      `\`--status\` must be \`uploading\`, \`processing\`, \`ready\`, or \`failed\`.\n  localpulse drafts list --status failed`,
    );
  }

  const apiUrl = env.api_url;
  const token = await requireTokenForEnv(env);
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

async function runDraftsCreate(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsCreateHelp());
    return;
  }

  const result = await runCreateAndUpload(parsed, env, {
    commandName: "drafts create",
    auditBlocks: false,
    draftStatus: "ready",
  });
  if (!result) return;

  const jsonOutput = hasOption(parsed, "json");
  const baseUrl = toFrontendBaseUrl(result.apiUrl);

  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ draft_id: result.draftId, status: "ready", edit_url: `${baseUrl}/publish/edit/${result.draftId}` })}\n`);
  } else {
    stdout.write(`Draft created: ${result.draftId}\n`);
    stdout.write(`Status: ready (not published)\n`);
    stdout.write(`Edit:   ${baseUrl}/publish/edit/${result.draftId}\n`);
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

async function runEdit(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(editHelp());
    return;
  }

  const subcommand = parsed.positionals[0];

  if (!subcommand) {
    throw new Error("Usage: localpulse edit <poster_id> [options]. Run `localpulse edit --help` for details.");
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = env.api_url;
  const token = await requireTokenForEnv(env);
  const posterId = subcommand;

  // If --set is present, this is an update; otherwise show editable fields
  const setValues = readStringArrayOption(parsed, "set");

  if (setValues && setValues.length > 0) {
    const fields = parseSetFlags(setValues);
    const result = await patchEvent(apiUrl, token, posterId, fields);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify(result, null, 2)}\n`);
    } else {
      stdout.write("Event updated.\n");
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
  const { event, media } = editable;

  stdout.write(`Event: ${event.title ?? "(no title)"}\n`);
  stdout.write(`Poster: ${editable.poster_id}\n\n`);

  stdout.write("Event fields:\n");
  const fieldOrder: (keyof typeof event)[] = [
    "title", "description", "event_datetime", "event_datetimes",
    "venue_city", "ticketing_url", "pricing",
    "is_cancelled", "is_sold_out", "is_postponed",
    "event_type", "tags",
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

  if (event.entities?.length) {
    stdout.write("\nEntities:\n");
    for (const ent of event.entities) {
      const role = ent.event_role ? ` (${ent.event_role})` : "";
      stdout.write(`  [${ent.entity_id}] ${ent.name} — ${ent.entity_type}${role}\n`);
      if (ent.description) {
        const desc = ent.description.length > 80 ? `${ent.description.slice(0, 77)}...` : ent.description;
        stdout.write(`       ${desc}\n`);
      }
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
  stdout.write(`  localpulse edit ${editable.poster_id} --set 'tags=["techno","house"]'\n`);
  stdout.write("  Entities: managed via the webapp or API (POST/PATCH/DELETE /api/events/{id}/entities)\n");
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
  publish        Publish an event from JSON + poster
  drafts list    List your submission drafts
  drafts create  Create a draft without publishing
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
  localpulse edit <poster_id>

Local dev:
  localpulse config set api-url http://localhost:8000
  localpulse search "amsterdam"
  localpulse config reset
`;
}

function configHelp(): string {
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

function publishHelp(): string {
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

function draftsHelp(): string {
  return `Usage: localpulse drafts <list|create> [options]

Subcommands:
  list     List your event submission drafts
  create   Create a draft without publishing

Run \`localpulse drafts list --help\` or \`localpulse drafts create --help\`
for subcommand details.

Examples:
  localpulse drafts list
  localpulse drafts list --status failed
  localpulse drafts create event.json poster.jpg
  localpulse drafts create event.json poster.jpg --dry-run
`;
}

function draftsListHelp(): string {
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

function draftsCreateHelp(): string {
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

Examples:
  localpulse drafts create event.json poster.jpg
  localpulse drafts create event.json poster.jpg --dry-run
  localpulse drafts create event.json poster.jpg --json
`;
}
