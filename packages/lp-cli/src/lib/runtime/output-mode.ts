/**
 * Process-wide output flags (`--json`, `--quiet`, color).
 *
 * Set once in `main()` right after argv is parsed, so low-level helpers
 * (config / credentials / pending-device loaders) that run BEFORE a
 * specific command handler is reached can still emit stderr warnings
 * in the right shape — structured JSONL when `--json` is set, plain
 * text otherwise. These helpers don't receive `parsed` themselves, so
 * a module-level singleton is the lightest plumbing.
 *
 * `--quiet` collapses stdout to one bare value per record (IDs, URLs)
 * for `xargs` / `while read` pipelines. JSON wins on conflict — agents
 * branching on the envelope shape don't get silent drops if both flags
 * are set; `setOutputMode` emits a `warning.flag_conflict` event when
 * both are passed.
 *
 * `colorEnabled` reflects whether human-mode output should carry ANSI
 * escapes. Resolved in `index.ts:main` via a 3-rule gate (json off,
 * quiet off, else picocolors.isColorSupported) and read by mid-helper
 * layers (emit/* default-path renderers) that don't get a `Styles`
 * threaded explicitly. View functions take `Styles` directly.
 *
 * Tests reset the flags between cases via `setJsonOutput(false)` /
 * `setQuietOutput(false)` / `setColorEnabled(false)`.
 */

let jsonOutput = false;
let quietOutput = false;
let colorEnabled = false;

export function setJsonOutput(flag: boolean): void {
  jsonOutput = flag;
}

export function getJsonOutput(): boolean {
  return jsonOutput;
}

export function setQuietOutput(flag: boolean): void {
  quietOutput = flag;
}

export function getQuietOutput(): boolean {
  return quietOutput;
}

export function setColorEnabled(flag: boolean): void {
  colorEnabled = flag;
}

export function getColorEnabled(): boolean {
  return colorEnabled;
}
