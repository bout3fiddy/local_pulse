/**
 * Append-only JSONL log of recently-used primary poster hashes.
 *
 * Used by `auditPosterContent`'s session-reuse vector. The log lives at
 * `${XDG_STATE_HOME:-~/.local/state}/localpulse/recent-poster-hashes.jsonl`
 * (matching the XDG Base Dir spec — config goes to `.config`, state to
 * `.local/state`). Entries older than 7 days are dropped on read.
 *
 * The log is best-effort: failures to read/write don't abort the
 * publish path. Worst case is a missed reuse detection on a single
 * stateless invocation.
 */

import { appendFile, readFile, mkdir } from "node:fs/promises";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

/** One log row. `timestamp` is an epoch millis integer. */
export interface RecentHashEntry {
  readonly hash: string;
  readonly timestamp: number;
  readonly path?: string;
  /** sha256 of the canonicalised event data this poster was last published
   *  with. Lets the audit distinguish a legit retry of the same event from
   *  a spam reuse of the same poster on a different event. Optional so old
   *  log lines (written before this field existed) still parse. */
  readonly eventHash?: string;
}

const SEVEN_DAYS_MS = 7 * 24 * 60 * 60 * 1000;

function logDir(): string {
  const xdg = process.env.XDG_STATE_HOME?.trim();
  if (xdg) return join(xdg, "localpulse");
  // Default per XDG: `$HOME/.local/state`.
  return join(homedir(), ".local", "state", "localpulse");
}

function logPath(): string {
  // Test override — keeps unit tests off the user's real state dir.
  const override = process.env.LP_POSTER_HASH_LOG?.trim();
  if (override) return override;
  return join(logDir(), "recent-poster-hashes.jsonl");
}

/**
 * Read the recent-hash log, dropping entries older than the rolling
 * window. Returns an empty list if the log is missing or unreadable.
 */
export async function readRecentPosterHashes(): Promise<RecentHashEntry[]> {
  const path = logPath();
  let raw: string;
  try {
    raw = await readFile(path, "utf8");
  } catch {
    return [];
  }
  const cutoff = Date.now() - SEVEN_DAYS_MS;
  const out: RecentHashEntry[] = [];
  for (const line of raw.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    try {
      const parsed = JSON.parse(trimmed) as Partial<RecentHashEntry>;
      if (
        typeof parsed.hash === "string" &&
        typeof parsed.timestamp === "number" &&
        parsed.timestamp >= cutoff
      ) {
        out.push({
          hash: parsed.hash.toLowerCase(),
          timestamp: parsed.timestamp,
          path: typeof parsed.path === "string" ? parsed.path : undefined,
          eventHash:
            typeof parsed.eventHash === "string" ? parsed.eventHash : undefined,
        });
      }
    } catch {
      // Skip malformed lines.
    }
  }
  return out;
}

/**
 * Append one usage entry to the log. The file grows linearly with
 * publish volume; the read path drops entries past the 7-day cutoff so
 * no compaction is needed on the write path.
 *
 * Best-effort: any IO error is swallowed (we log the warning to
 * stderr). The publish path stays on the happy path.
 */
export async function recordPosterHashUsage(
  hash: string,
  path: string,
  eventHash?: string,
): Promise<void> {
  const entry: RecentHashEntry = {
    hash: hash.toLowerCase(),
    timestamp: Date.now(),
    path,
    ...(eventHash ? { eventHash } : {}),
  };
  const dest = logPath();
  try {
    await mkdir(dirname(dest), { recursive: true });
    await appendFile(dest, JSON.stringify(entry) + "\n", "utf8");
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    process.stderr.write(
      `Warning: could not record poster-hash usage to ${dest}: ${detail}\n`,
    );
  }
}
