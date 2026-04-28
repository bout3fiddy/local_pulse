import { stdout } from "node:process";

import { eventInputJsonSchema, getSchemaAtPath } from "@localpulse/api-contracts";

import {
  hasOption,
  readStringOption,
  validateFlags,
  type parseArgv,
} from "../../lib/runtime";
import { draftsSchemaHelp } from "../../help";

/**
 * `localpulse drafts schema` — print the JSON Schema describing the
 * event-input payload that `drafts lint`, `drafts create`, and
 * `events publish` all parse against.
 *
 * `--field <path>` resolves a fragment using the same dotted-bracket
 * syntax as audit `field` paths (e.g. `entities[].links[].type`); `[]`
 * walks an array's `items` schema. Unknown paths exit non-zero with
 * the nearest valid prefix.
 */
export function runDraftsSchema(parsed: ReturnType<typeof parseArgv>): void {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsSchemaHelp());
    return;
  }
  validateFlags(parsed, "drafts/schema", "drafts schema");

  const fieldPath = readStringOption(parsed, "field");
  const schema = eventInputJsonSchema();

  if (fieldPath == null) {
    stdout.write(`${JSON.stringify(schema, null, 2)}\n`);
    return;
  }

  const result = getSchemaAtPath(schema, fieldPath);
  if (!result.found) {
    const nearest = result.nearestPrefix === "" ? "(root)" : result.nearestPrefix;
    throw new Error(
      `Unknown field path '${fieldPath}'. Nearest valid prefix: ${nearest}. Run \`localpulse drafts schema\` to see the full schema.`,
    );
  }
  stdout.write(`${JSON.stringify(result.schema, null, 2)}\n`);
}
