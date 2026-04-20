import { describe } from "bun:test";

/**
 * Build a `describe` alternative that SKIPs when the given env var is
 * unset. Integration suites that need a real Postgres share this gate so
 * the test harness stays CI-friendly without inventing per-suite patterns.
 */
export function describeIfEnv(
  envVar: string,
): (name: string, fn: () => void) => void {
  if (process.env[envVar]) return describe;
  return (name: string, _fn: () => void) => {
    console.warn(
      `[SKIP] ${name} — ${envVar} not set. Point it at a disposable Postgres to run.`,
    );
  };
}
