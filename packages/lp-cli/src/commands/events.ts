import { stdout } from "node:process";

import { hasOption, type ResolvedEnv, type parseArgv } from "../lib/runtime";
import { eventsHelp } from "../help";
import { runEventsList } from "./events-list";
import { runShow } from "./show";

export async function runEventsRouter(
  parsed: ReturnType<typeof parseArgv>,
  env: ResolvedEnv,
): Promise<void> {
  if (hasOption(parsed, "help") && parsed.positionals.length === 0) {
    stdout.write(eventsHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  if (subcommand === "list") {
    parsed.positionals = parsed.positionals.slice(1);
    await runEventsList(parsed, env);
    return;
  }
  if (subcommand === "show") {
    parsed.positionals = parsed.positionals.slice(1);
    await runShow(parsed, env);
    return;
  }
  throw new Error(
    "Usage: localpulse events <list|show>. Run `localpulse events --help` for details.",
  );
}
