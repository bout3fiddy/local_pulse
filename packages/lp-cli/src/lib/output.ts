import { hasOption, readStringOption, type ParsedArgv } from "./argv";

export type OutputFormat = "json";

export function resolveOutputOptions(parsed: ParsedArgv): {
  filterOutput?: string;
  format: OutputFormat;
} {
  const requestedFormat = readStringOption(parsed, "format");
  if (requestedFormat && requestedFormat !== "json") {
    throw new Error("Only `--format json` is currently supported.");
  }

  return {
    filterOutput: readStringOption(parsed, "filter-output"),
    format: "json",
  };
}

export function printSuccess(
  payload: unknown,
  parsed: ParsedArgv,
): void {
  const options = resolveOutputOptions(parsed);
  const filtered = options.filterOutput ? applyFilterOutput(payload, options.filterOutput) : payload;
  process.stdout.write(`${JSON.stringify(filtered, null, 2)}\n`);
}

export function printError(error: unknown, parsed?: ParsedArgv): void {
  const message = error instanceof Error ? error.message : String(error);
  const wantsJson = parsed ? hasOption(parsed, "format") || hasOption(parsed, "filter-output") : false;
  if (wantsJson || !process.stderr.isTTY) {
    process.stderr.write(`${JSON.stringify({ error: { message } }, null, 2)}\n`);
    return;
  }
  process.stderr.write(`${message}\n`);
}

function applyFilterOutput(payload: unknown, expression: string): unknown {
  const paths = expression
    .split(",")
    .map((value) => value.trim())
    .filter(Boolean);

  if (paths.length === 0) {
    return payload;
  }
  if (paths.length === 1) {
    return getPathValue(payload, paths[0]);
  }

  const result: Record<string, unknown> = {};
  for (const path of paths) {
    result[path] = getPathValue(payload, path);
  }
  return result;
}

function getPathValue(payload: unknown, path: string): unknown {
  let current: unknown = payload;
  for (const segment of path.split(".")) {
    if (current === null || current === undefined) {
      return undefined;
    }

    const match = /^([^\[]+)(?:\[(\d+)\])?$/.exec(segment);
    if (!match) {
      return undefined;
    }

    const [, key, index] = match;
    if (typeof current !== "object" || Array.isArray(current)) {
      return undefined;
    }
    current = (current as Record<string, unknown>)[key];

    if (index !== undefined) {
      if (!Array.isArray(current)) {
        return undefined;
      }
      current = current[Number(index)];
    }
  }
  return current;
}
