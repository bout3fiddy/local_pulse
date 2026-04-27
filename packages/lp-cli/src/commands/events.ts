import { stdout } from "node:process";

import { hasOption, type ResolvedEnv, type parseArgv } from "../lib/runtime";
import { eventsHelp } from "../help";
import { runEdit } from "./edit";
import { runPublish } from "./publish";
import { runSearch } from "./search";
import { runShow } from "./show";

/**
 * `localpulse events <verb>` router. Dispatches to the existing
 * publish/search/show/edit handlers; the verb stays the source of
 * truth for its own help, validation, and envelope shape — this layer
 * only shifts the positional and forwards.
 */
export async function runEventsRouter(
  parsed: ReturnType<typeof parseArgv>,
  env: ResolvedEnv,
): Promise<void> {
  if (hasOption(parsed, "help") && parsed.positionals.length === 0) {
    stdout.write(eventsHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  if (subcommand === "publish") {
    parsed.positionals = parsed.positionals.slice(1);
    await runPublish(parsed, env);
    return;
  }
  if (subcommand === "search") {
    parsed.positionals = parsed.positionals.slice(1);
    await runSearch(parsed, env);
    return;
  }
  if (subcommand === "show") {
    parsed.positionals = parsed.positionals.slice(1);
    await runShow(parsed, env);
    return;
  }
  if (subcommand === "edit") {
    parsed.positionals = parsed.positionals.slice(1);
    await runEdit(parsed, env);
    return;
  }
  throw new Error(
    "Usage: localpulse events <publish|search|show|edit>. Run `localpulse events --help` for details.",
  );
}
