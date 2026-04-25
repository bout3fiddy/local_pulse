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
    fields[key] = parseFieldValue(rawValue);
  }
  return fields;
}

export function parseFieldValue(raw: string): unknown {
  if (raw === "true") return true;
  if (raw === "false") return false;
  if (raw === "null") return null;
  if ((raw.startsWith("[") && raw.endsWith("]")) || (raw.startsWith("{") && raw.endsWith("}"))) {
    try { return JSON.parse(raw); } catch { /* fall through to string */ }
  }
  return raw;
}
