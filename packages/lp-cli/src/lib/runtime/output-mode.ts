/**
 * Process-wide `--json` flag.
 *
 * Set once in `main()` right after argv is parsed, so low-level helpers
 * (config / credentials / pending-device loaders) that run BEFORE a
 * specific command handler is reached can still emit stderr warnings
 * in the right shape — structured JSONL when `--json` is set, plain
 * text otherwise. These helpers don't receive `parsed` themselves, so
 * a module-level singleton is the lightest plumbing.
 *
 * Tests reset the flag between cases via `setJsonOutput(false)`.
 */

let jsonOutput = false;

export function setJsonOutput(flag: boolean): void {
  jsonOutput = flag;
}

export function getJsonOutput(): boolean {
  return jsonOutput;
}
