#!/usr/bin/env bun
import { stdout } from "node:process";

import pc from "picocolors";

import {
  hasOption,
  parseArgv,
  resolveEnvContext,
  setColorEnabled,
  setJsonOutput,
  setQuietOutput,
} from "./lib/runtime";
import { classifyError, emitError, emitWarning } from "./lib/emit";
import { rootHelp } from "./help";
import { runCities } from "./commands/cities";
import { runConfig } from "./commands/config";
import { runEventsRouter } from "./commands/events";
import packageJson from "../package.json";

const VERSION = packageJson.version;

void main(process.argv.slice(2));

async function main(argv: string[]): Promise<void> {
  setColorEnabled(pc.isColorSupported);

  if (argv.length === 0 || argv[0] === "--help" || argv[0] === "-h") {
    stdout.write(rootHelp());
    return;
  }

  if (argv[0] === "--version") {
    stdout.write(`${VERSION}\n`);
    return;
  }

  if (argv[0]!.startsWith("--")) {
    process.stderr.write(
      `Unknown command: ${argv[0]}. Flags must follow the command name. Example: \`localpulse cities --json\`. Run \`localpulse --help\` for usage.\n`,
    );
    process.exitCode = 1;
    return;
  }

  const [command, ...rest] = argv;
  const parsed = parseArgv(rest);
  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = hasOption(parsed, "quiet");
  setJsonOutput(jsonOutput);
  setQuietOutput(quietOutput);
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

    const env = await resolveEnvContext();

    switch (command) {
      case "cities":
        await runCities(parsed, env);
        break;
      case "events":
        await runEventsRouter(parsed, env);
        break;
      default:
        throw new Error(
          `Unknown command: ${command}. Run \`localpulse --help\` for usage.`,
        );
    }
  } catch (error) {
    emitError(classifyError(error), { jsonOutput });
  }
}
