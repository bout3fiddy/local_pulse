/**
 * Frontend re-export of the shared embed registry. `extractEmbedUrls` and
 * `mergeEmbedsForSave` orchestrate the `EventDetail` shape and stay here.
 */
import type { EventDetail } from "@localpulse/api-contracts";
import { resolveEmbed } from "@localpulse/api-contracts";

export {
  describeProviders,
  detectEmbedProvider,
  pickBestEmbed,
  resolveEmbed,
  type EmbedPlatform,
  type ResolvedEmbed,
} from "@localpulse/api-contracts";

function isEmbeddable(url: string): boolean {
  return resolveEmbed(url) !== null;
}

/**
 * Extract a single headline embed URL for the event page about section.
 * Prefers an entry tagged `context: "headliner"`; otherwise falls back to
 * the first embeddable event-level entry. Respects an explicitly empty
 * `event.embed_urls` (no performer-data fallback).
 */
export function extractEmbedUrls(detail: EventDetail): string[] {
  if (detail.event.embed_urls) {
    const headliner = detail.event.embed_urls.find(
      (e) => e.url && e.context === "headliner" && isEmbeddable(e.url),
    );
    if (headliner) return [headliner.url];
    const first = detail.event.embed_urls.find(
      (e) => e.url && isEmbeddable(e.url),
    );
    if (first) return [first.url];
    return [];
  }
  return [];
}

type EmbedEntry = { url: string; platform: string; context?: string };

/**
 * Build the embed_urls payload for a save, merging user-visible draft entries
 * with hidden event.embed_urls entries the user doesn't manage directly.
 *
 * An empty visible list means the user explicitly deleted all displayed
 * embeds — honour that rather than silently re-adding hidden per-performer
 * entries on reload.
 */
export function mergeEmbedsForSave(
  visible: EmbedEntry[],
  eventEmbeds: EmbedEntry[],
  displayedUrls: string[],
): EmbedEntry[] {
  if (!visible.length) return [];
  if (!eventEmbeds.length) return visible;
  const displayedSet = new Set(displayedUrls);
  const hidden = eventEmbeds.filter((e) => !displayedSet.has(e.url));
  return [...visible, ...hidden];
}
