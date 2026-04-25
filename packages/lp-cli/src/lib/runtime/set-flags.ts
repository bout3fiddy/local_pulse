/**
 * Shared `--set key=value` parsing used by `localpulse edit` and
 * `localpulse drafts edit`. Values are auto-coerced: `true`/`false` →
 * boolean, `null` → null, JSON arrays/objects parsed, everything else
 * left as the raw string.
 */

export function parseSetFlags(pairs: string[]): Record<string, unknown> {
  const fields: Record<string, unknown> = {};
  for (const pair of pairs) {
    const eqIdx = pair.indexOf("=");
    if (eqIdx === -1) {
      throw new Error(`Invalid --set format: "${pair}". Expected key=value (e.g. --set title="New Title").`);
    }
    const key = pair.slice(0, eqIdx).trim();
    const rawValue = pair.slice(eqIdx + 1);
    if (!key) {
      throw new Error(`Empty key in --set: "${pair}".`);
    }
    fields[key] = parseFieldValue(rawValue, key);
  }
  return fields;
}

export function parseFieldValue(raw: string, key?: string): unknown {
  if (raw === "true") return true;
  if (raw === "false") return false;
  if (raw === "null") return null;
  if ((raw.startsWith("[") && raw.endsWith("]")) || (raw.startsWith("{") && raw.endsWith("}"))) {
    // WP-05: a value that looks like a JSON array or object MUST parse
    // as JSON. The earlier silent fallback to string left an agent
    // unsure whether `--set tags='["a","b"]'` had been parsed as an
    // array (intent) or as a literal string (footgun) when the JSON
    // was even slightly malformed. Failing loudly here is the
    // editorial-discipline choice.
    try {
      return JSON.parse(raw);
    } catch (error) {
      const detail = error instanceof Error ? error.message : String(error);
      const target = key ? `\`--set ${key}=...\`` : "the --set value";
      throw new Error(
        `Invalid JSON in ${target}: ${detail}. Bracket-shaped values must be valid JSON. Use single quotes around the whole argument and double quotes inside, e.g. --set tags='["techno","house"]'.`,
      );
    }
  }
  return raw;
}
