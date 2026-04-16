/**
 * Embed domain — platform detection + URL builders for Spotify, SoundCloud,
 * and YouTube references embedded in event pages and drafts.
 *
 * Consumed by `components/ui/EmbedIframe`, `components/publish/EntitySheet`,
 * `pages/event/EventPage`, and `pages/publish/DraftEventPage`.
 *
 * Barrel re-export so callers can import from `@/lib/embeds` without knowing
 * the internal module layout.
 */
export * from './embeds';
