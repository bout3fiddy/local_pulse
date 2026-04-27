#!/usr/bin/env bun
import { stdout } from "node:process";

import pc from "picocolors";

import { hasOption, parseArgv } from "./lib/runtime";
import { resolveEnvContext } from "./lib/runtime";
import { classifyError, emitError, emitWarning } from "./lib/emit";
import { setColorEnabled, setJsonOutput, setQuietOutput } from "./lib/runtime";
import { rootHelp } from "./help";
import { runAuth } from "./commands/auth";
import { runConfig } from "./commands/config";
import { runDraftsRouter } from "./commands/drafts";
import { runEventsRouter } from "./commands/events";
import packageJson from "../package.json";

const VERSION = packageJson.version;

// Legacy root verbs that moved under `events <verb>` in 0.12.0. We keep
// the names known so we can emit a precise redirect instead of the
// generic "unknown command" error — agents on stale help text otherwise
// have to guess where the verb went.
const RENAMED_ROOT_VERBS: ReadonlyMap<string, string> = new Map([
  ["publish", "events publish"],
  ["search", "events search"],
  ["edit", "events edit"],
]);

void main(process.argv.slice(2));

async function main(argv: string[]): Promise<void> {
  // Resolve the color gate first so the early --help / --version paths
  // (which short-circuit before the per-command flag parse below) still
  // see the right Styles. --json / --quiet are per-command, never
  // combined with bare --help / --version, so defaulting them to false
  // here is safe; the full gate (including their suppression) runs
  // again after parseArgv.
  setColorEnabled(pc.isColorSupported);

  if (argv.length === 0 || argv[0] === "--help" || argv[0] === "-h") {
    stdout.write(rootHelp());
    return;
  }

  if (argv[0] === "--version") {
    stdout.write(`${VERSION}\n`);
    return;
  }

  // A bare `--flag` as the first argv slot is always a usage error —
  // `--json` and friends are per-command flags. Print a concrete example
  // pointing at the canonical placement so an agent doesn't keep guessing.
  if (argv[0]!.startsWith("--")) {
    process.stderr.write(
      `Unknown command: ${argv[0]}. Flags must follow the command name. Example: \`localpulse events publish event.json poster.jpg --json\`. Run \`localpulse --help\` for usage.\n`,
    );
    process.exitCode = 1;
    return;
  }

  const [command, ...rest] = argv;
  const parsed = parseArgv(rest);
  // Propagate global output flags to module-level helpers that run
  // before a specific command handler is reached (config / credentials /
  // pending-device loaders) so their stderr warnings emit in the right
  // shape — JSONL when the caller asked for JSON, plain text otherwise.
  // `--quiet` collapses success stdout to bare values; JSON wins on
  // conflict and we surface that as a warning event so the override is
  // never silent.
  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = hasOption(parsed, "quiet");
  setJsonOutput(jsonOutput);
  setQuietOutput(quietOutput);
  // Color gate: --json and --quiet always suppress (ANSI in either path
  // would break the agent contract / pipe consumers). Otherwise defer to
  // picocolors.isColorSupported, which already does TTY + NO_COLOR /
  // FORCE_COLOR / CI detection. We keep the env-var support implicit
  // (accessibility default) but don't advertise it as a CLI knob.
  setColorEnabled(!jsonOutput && !quietOutput && pc.isColorSupported);
  if (jsonOutput && quietOutput) {
    emitWarning(
      "flag_conflict",
      { winning: "json", losing: "quiet" },
      {
        jsonOutput,
        humanText:
          "Warning: --json and --quiet were both passed; --json wins (one envelope per stdout line).\n",
      },
    );
  }

  try {
    if (command === "config") {
      await runConfig(parsed);
      return;
    }

    if (RENAMED_ROOT_VERBS.has(command!)) {
      const next = RENAMED_ROOT_VERBS.get(command!)!;
      throw new Error(
        `Unknown command: \`${command}\`. This verb moved under \`events\` in 0.12.0; use \`localpulse ${next}${rest.length > 0 ? " " + rest.join(" ") : ""}\` instead. Run \`localpulse --help\` for the full command set.`,
      );
    }

    const env = await resolveEnvContext();

    switch (command) {
      case "auth":
        await runAuth(parsed, env);
        break;
      case "events":
        await runEventsRouter(parsed, env);
        break;
      case "drafts":
        await runDraftsRouter(parsed, env);
        break;
      default:
        throw new Error(`Unknown command: ${command}. Run \`localpulse --help\` for usage.`);
    }
  } catch (error) {
    emitError(classifyError(error), { jsonOutput });
  }
}
