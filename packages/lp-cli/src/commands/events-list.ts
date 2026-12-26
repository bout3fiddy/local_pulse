import { stdout } from "node:process";

import { LIST_LIMIT_MAX } from "@localpulse/api-contracts";

import {
  hasOption,
  readNumberOption,
  readStringOption,
  validateFlags,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import type { SuccessEnvelope } from "../lib/emit";
import { fetchEventsList } from "../lib/wire";
import { currentStyles, formatEventsList } from "../lib/render";
import { eventsListHelp } from "../help";

export async function runEventsList(
  parsed: ReturnType<typeof parseArgv>,
  env: ResolvedEnv,
): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(eventsListHelp());
    return;
  }
  validateFlags(parsed, "events/list", "events list");

  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = hasOption(parsed, "quiet");

  const city = readStringOption(parsed, "city");
  const kind = readStringOption(parsed, "kind");
  const free = hasOption(parsed, "free");
  const dateFrom = readStringOption(parsed, "date-from");
  const dateTo = readStringOption(parsed, "date-to");
  const limit = readNumberOption(parsed, "limit");
  const offset = readNumberOption(parsed, "offset");

  if (limit !== undefined && (!Number.isInteger(limit) || limit < 1 || limit > LIST_LIMIT_MAX)) {
    throw new Error(`--limit must be an integer between 1 and ${LIST_LIMIT_MAX}.`);
  }
  if (offset !== undefined && (!Number.isInteger(offset) || offset < 0)) {
    throw new Error("--offset must be an integer >= 0.");
  }

  const response = await fetchEventsList(env.api_url, {
    city,
    kind,
    free: free ? true : undefined,
    dateFrom,
    dateTo,
    limit,
    offset,
  });

  if (jsonOutput) {
    const envelope: SuccessEnvelope = {
      status: "success",
      code: "events_listed",
      ...response,
    };
    stdout.write(`${JSON.stringify(envelope)}\n`);
    return;
  }

  if (quietOutput) {
    for (const event of response.events) {
      stdout.write(`${event.poster_id}\n`);
    }
    return;
  }

  stdout.write(formatEventsList(response, currentStyles()));
}
