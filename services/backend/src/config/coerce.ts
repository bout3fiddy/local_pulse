/**
 * Env-value coercion helpers used by `env.ts`. Split out to keep the
 * settings schema file at <=500 LOC (project budget).
 */

import { stripWrappingQuotes } from "../shared/text-utils";

const BOOL_TRUE = new Set(["1", "true", "yes", "on"]);
const BOOL_FALSE = new Set(["0", "false", "no", "off", ""]);

export function asBool(raw: string | undefined, fallback: boolean): boolean {
  if (raw === undefined) return fallback;
  const lower = raw.trim().toLowerCase();
  if (BOOL_TRUE.has(lower)) return true;
  if (BOOL_FALSE.has(lower)) return false;
  return fallback;
}

export function asString(raw: string | undefined): string | undefined {
  if (raw === undefined) return undefined;
  const cleaned = stripWrappingQuotes(raw);
  return cleaned === "" ? undefined : cleaned;
}

export function asOptionalString(
  raw: string | undefined,
  fallback?: string,
): string | undefined {
  const cleaned = asString(raw);
  if (cleaned !== undefined) return cleaned;
  return fallback;
}

export function asRequiredString(
  raw: string | undefined,
  fallback: string,
): string {
  const cleaned = asString(raw);
  return cleaned ?? fallback;
}

export function asNumber(
  raw: string | undefined,
  fallback: number,
): number {
  if (raw === undefined) return fallback;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : fallback;
}

export function asInt(raw: string | undefined, fallback: number): number {
  if (raw === undefined) return fallback;
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) ? parsed : fallback;
}

export function firstDefined(...keys: string[]): string | undefined {
  for (const key of keys) {
    const value = process.env[key];
    if (value !== undefined && value !== "") {
      return value;
    }
  }
  return undefined;
}

export function parseCsv(raw: string | undefined): string[] {
  if (!raw) return [];
  return raw
    .split(",")
    .map((entry) => entry.trim())
    .filter(Boolean);
}

export function isTestEnv(): boolean {
  // `Bun.jest` is present in every Bun runtime — it's not a reliable
  // signal for "running under `bun test`". Rely on env vars the test
  // runner sets instead.
  return process.env.BUN_TEST === "1" || process.env.NODE_ENV === "test";
}
