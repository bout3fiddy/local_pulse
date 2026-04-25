import { stdout } from "node:process";

import { CLI_TIME_INTENTS, type CliTimeIntent } from "@localpulse/api-contracts";

import {
  hasOption,
  readNumberOption,
  readStringOption,
  validateFlags,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import type { SuccessEnvelope } from "../lib/emit";
import { searchCliEvents, type SearchEventCard } from "../lib/wire";
import { searchHelp } from "../help";

export async function runSearch(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(searchHelp());
    return;
  }
  validateFlags(parsed, "events/search", "events search");

  const query = parsed.positionals.join(" ").trim();
  if (!query) {
    throw new Error("Search query is required.\n  localpulse events search \"amsterdam\"\n  localpulse events search --help");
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
    const envelope: SuccessEnvelope = { status: "success", code: "search_results", ...result };
    stdout.write(`${JSON.stringify(envelope, null, 2)}\n`);
    return;
  }

  const quietOutput = hasOption(parsed, "quiet");
  if (quietOutput) {
    for (const card of result.results) {
      stdout.write(`${card.frontend_url}\n`);
    }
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
    stdout.write(`\n(more results: localpulse events search "${query}" --cursor ${result.next_cursor})\n`);
  }
}

function printSearchCard(card: SearchEventCard): void {
  const parts = [card.title ?? "Untitled"];
  if (card.event_datetime) {
    parts.push(card.event_datetime);
  }
  // WP-06 removed the dead `card.location` fallback: the backend never
  // populated it, so the branch was unreachable.
  if (card.venue_name && card.venue_city) {
    parts.push(`${card.venue_name}, ${card.venue_city}`);
  }
  stdout.write(`${parts.join(" — ")}\n`);
  stdout.write(`  ${card.frontend_url}\n`);
}

function readDateFilterOption(
  parsed: ReturnType<typeof parseArgv>,
): CliTimeIntent | undefined {
  const value = readStringOption(parsed, "date");
  if (!value) {
    return undefined;
  }
  if ((CLI_TIME_INTENTS as readonly string[]).includes(value)) {
    return value as CliTimeIntent;
  }
  throw new Error(
    `\`--date\` must be ${CLI_TIME_INTENTS.join(", ")}.\n  localpulse events search "amsterdam" --date today --tz Europe/Amsterdam`,
  );
}
