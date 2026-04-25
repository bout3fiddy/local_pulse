#!/usr/bin/env bun
import { stdout } from "node:process";

import { hasOption, parseArgv } from "./lib/runtime";
import { resolveEnvContext } from "./lib/runtime";
import { classifyError, emitError } from "./lib/emit";
import { setJsonOutput } from "./lib/runtime";
import { rootHelp } from "./help";
import { runAuth } from "./commands/auth";
import { runConfig } from "./commands/config";
import { runDraftsRouter } from "./commands/drafts";
import { runEdit } from "./commands/edit";
import { runPublish } from "./commands/publish";
import { runSearch } from "./commands/search";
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
  // Propagate the `--json` flag to module-level helpers that run before
  // a specific command handler is reached (config / credentials /
  // pending-device loaders) so their stderr warnings emit as structured
  // JSONL when the caller asked for JSON.
  setJsonOutput(hasOption(parsed, "json"));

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
    emitError(classifyError(error), { jsonOutput: hasOption(parsed, "json") });
  }
}
