export type ParsedArgv = {
  options: Map<string, Array<string | true>>;
  positionals: string[];
};

export function parseArgv(argv: string[]): ParsedArgv {
  const options = new Map<string, Array<string | true>>();
  const positionals: string[] = [];

  for (let index = 0; index < argv.length; index += 1) {
    const token = argv[index];
    if (!token) {
      continue;
    }

    if (token === "--") {
      positionals.push(...argv.slice(index + 1));
      break;
    }

    if (token === "-h") {
      appendOption(options, "help", true);
      continue;
    }

    if (!token.startsWith("--")) {
      positionals.push(token);
      continue;
    }

    const trimmed = token.slice(2);
    const equalsIndex = trimmed.indexOf("=");
    if (equalsIndex >= 0) {
      const name = trimmed.slice(0, equalsIndex);
      const value = trimmed.slice(equalsIndex + 1);
      appendOption(options, name, value);
      continue;
    }

    const next = argv[index + 1];
    if (next && !next.startsWith("-")) {
      appendOption(options, trimmed, next);
      index += 1;
      continue;
    }

    appendOption(options, trimmed, true);
  }

  return { options, positionals };
}

export function hasOption(parsed: ParsedArgv, name: string): boolean {
  return parsed.options.has(name);
}

export function readStringOption(parsed: ParsedArgv, name: string): string | undefined {
  const values = parsed.options.get(name);
  if (!values || values.length === 0) {
    return undefined;
  }
  const value = values.at(-1);
  if (value === true) {
    throw new Error(`\`--${name}\` requires a value.`);
  }
  return value;
}

export function readStringArrayOption(parsed: ParsedArgv, name: string): string[] | undefined {
  const values = parsed.options.get(name);
  if (!values || values.length === 0) {
    return undefined;
  }
  return values.map((value) => {
    if (value === true) {
      throw new Error(`\`--${name}\` requires a value.`);
    }
    return value;
  });
}

export function readBooleanOption(parsed: ParsedArgv, name: string): boolean | undefined {
  const values = parsed.options.get(name);
  if (!values || values.length === 0) {
    return undefined;
  }

  const value = values.at(-1);
  if (value === true) {
    return true;
  }
  if (value === undefined) {
    return undefined;
  }

  const normalized = value.trim().toLowerCase();
  if (["1", "true", "yes", "on"].includes(normalized)) {
    return true;
  }
  if (["0", "false", "no", "off"].includes(normalized)) {
    return false;
  }
  throw new Error(`\`--${name}\` must be true or false.`);
}

export function readNumberOption(parsed: ParsedArgv, name: string): number | undefined {
  const value = readStringOption(parsed, name);
  if (value === undefined) {
    return undefined;
  }
  const parsedNumber = Number(value);
  if (!Number.isFinite(parsedNumber)) {
    throw new Error(`\`--${name}\` must be a number.`);
  }
  return parsedNumber;
}

function appendOption(
  options: Map<string, Array<string | true>>,
  name: string,
  value: string | true,
): void {
  const existing = options.get(name) ?? [];
  existing.push(value);
  options.set(name, existing);
}
