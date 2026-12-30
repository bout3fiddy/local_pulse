/**
 * Contract for `POST /api/count`: anonymous daily totals.
 *
 * A request says that something happened, in which city and through which
 * source. It carries nothing about who did it: no id, cookie or query text.
 */

import { z } from "zod";

/** Actions a browser may report. */
export const BROWSER_COUNT_ACTIONS = [
  "visit",
  "event_view",
  "ticket_click",
  "calendar_save",
] as const;

export type BrowserCountAction = (typeof BROWSER_COUNT_ACTIONS)[number];

/**
 * `feed_fetch` is counted by the server when a calendar feed is read;
 * `agent_surface` is counted when an agent/machine-readable endpoint is hit.
 */
export type CountAction = BrowserCountAction | "feed_fetch" | "agent_surface";

const BOT_RE = /bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit/i;

/** Crawlers are not counted. Read once; the user agent is never stored. */
export function isBot(userAgent: string | null | undefined): boolean {
  return !userAgent || BOT_RE.test(userAgent);
}

export const COUNT_SOURCE_DIRECT = "direct";
const COUNT_LABEL_MAX_LENGTH = 60;
const COUNT_LABEL_RE = /^[\p{L}\p{N}][\p{L}\p{N}._-]*$/u;

const CountLabelSchema = z
  .string()
  .max(COUNT_LABEL_MAX_LENGTH)
  .regex(COUNT_LABEL_RE);

export const CountRequestSchema = z
  .object({
    action: z.enum(BROWSER_COUNT_ACTIONS),
    city: CountLabelSchema.nullable(),
    source: CountLabelSchema,
  })
  .strict();

export type CountRequest = z.infer<typeof CountRequestSchema>;

/** Turn a link tag or host name into a label the schema accepts, or null. */
export function normalizeCountLabel(raw: string | null | undefined): string | null {
  const label = (raw ?? "")
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}._-]+/gu, "-")
    .replace(/^[._-]+/, "")
    .slice(0, COUNT_LABEL_MAX_LENGTH)
    .replace(/[._-]+$/, "");
  return label || null;
}
