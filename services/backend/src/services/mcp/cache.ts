/**
 * Bounded in-memory TTL cache for read-only MCP `tools/call` responses.
 *
 * Cloudflare cannot cache `POST /mcp`, so this keeps repeated agent queries
 * in RAM inside the single backend container instead of hitting Postgres.
 */

export const MCP_CACHE_TTL_MS = 60_000;
export const MCP_CACHE_MAX_ENTRIES = 500;

export interface CachedToolPayload {
  readonly structuredContent: unknown;
  readonly content: ReadonlyArray<{ readonly type: "text"; readonly text: string }>;
  readonly isError: false;
}

interface CacheEntry {
  readonly value: CachedToolPayload;
  readonly expiresAt: number;
}

function stableStringify(value: unknown): string {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map((item) => stableStringify(item)).join(",")}]`;
  }
  const entries = Object.entries(value as Record<string, unknown>)
    .filter(([, v]) => v !== undefined)
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  return `{${entries
    .map(([k, v]) => `${JSON.stringify(k)}:${stableStringify(v)}`)
    .join(",")}}`;
}

export function buildToolCacheKey(toolName: string, args: unknown): string {
  return `${toolName}:${stableStringify(args)}`;
}

export class McpToolCache {
  private readonly store = new Map<string, CacheEntry>();
  private readonly ttlMs: number;
  private readonly maxEntries: number;
  private readonly now: () => number;

  constructor(options?: {
    ttlMs?: number;
    maxEntries?: number;
    now?: () => number;
  }) {
    this.ttlMs = options?.ttlMs ?? MCP_CACHE_TTL_MS;
    this.maxEntries = options?.maxEntries ?? MCP_CACHE_MAX_ENTRIES;
    this.now = options?.now ?? (() => Date.now());
  }

  get(key: string): CachedToolPayload | undefined {
    const entry = this.store.get(key);
    if (!entry) return undefined;
    if (this.now() >= entry.expiresAt) {
      this.store.delete(key);
      return undefined;
    }
    return entry.value;
  }

  set(key: string, value: CachedToolPayload): void {
    if (this.store.has(key)) {
      this.store.delete(key);
    } else if (this.store.size >= this.maxEntries) {
      const oldestKey = this.store.keys().next().value;
      if (oldestKey !== undefined) this.store.delete(oldestKey);
    }
    this.store.set(key, {
      value,
      expiresAt: this.now() + this.ttlMs,
    });
  }

  clear(): void {
    this.store.clear();
  }

  get size(): number {
    return this.store.size;
  }
}

export const mcpToolCache = new McpToolCache();

export function resetMcpToolCacheForTesting(): void {
  mcpToolCache.clear();
}
