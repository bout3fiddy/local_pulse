import { stdout } from "node:process";

import {
  hasOption,
  validateFlags,
  reportEventNotFound,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import { CliApiError, fetchEditable } from "../lib/wire";
import { ensureAuthenticatedToken } from "../lib/auth";
import { currentStyles, formatEditableEvent } from "../lib/render";
import { showHelp } from "../help";

export async function runShow(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(showHelp());
    return;
  }
  validateFlags(parsed, "events/show", "events show");

  const posterId = parsed.positionals[0];
  if (!posterId?.trim()) {
    throw new Error(
      "Usage: localpulse events show <poster_id> [--json]. Run `localpulse events show --help` for details.",
    );
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = env.api_url;
  const token = await ensureAuthenticatedToken(env, parsed);

  try {
    const editable = await fetchEditable(apiUrl, token, posterId);
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify({ status: "success", code: "event_show", ...editable }, null, 2)}\n`,
      );
      return;
    }
    stdout.write(formatEditableEvent(editable, currentStyles()));
  } catch (err) {
    if (err instanceof CliApiError && err.httpStatus === 404) {
      reportEventNotFound(posterId, { jsonOutput });
      return;
    }
    throw err;
  }
}
