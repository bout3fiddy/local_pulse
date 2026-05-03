import { stdout } from "node:process";

import { hasOption, type ResolvedEnv, type parseArgv } from "../../lib/runtime";
import { draftsHelp } from "../../help";
import { runDraftsCreate } from "./create";
import { runDraftsDelete } from "./delete";
import { runDraftsEdit } from "./edit";
import { runDraftsLint } from "./lint";
import { runDraftsList } from "./list";
import { runDraftsPublish } from "./publish";
import { runDraftsSchema } from "./schema";

export async function runDraftsRouter(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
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
  } else if (subcommand === "edit") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsEdit(parsed, env);
  } else if (subcommand === "schema") {
    parsed.positionals = parsed.positionals.slice(1);
    runDraftsSchema(parsed);
  } else if (subcommand === "lint") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsLint(parsed);
  } else if (subcommand === "delete") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsDelete(parsed, env);
  } else if (subcommand === "publish") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsPublish(parsed, env);
  } else {
    throw new Error(
      "Usage: localpulse drafts <list|create|edit|schema|lint|delete|publish>. Run `localpulse drafts --help` for details.",
    );
  }
}
