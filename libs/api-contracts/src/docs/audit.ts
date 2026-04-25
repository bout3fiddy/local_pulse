import type { AuditCheck } from "./types";

export const AUDIT_CHECKS: AuditCheck[] = [
  {
    section: "Core fields",
    required: "`title`, `venue_name`, `event_datetime_ranges`",
    checks:
      "Title and venue must be non-trivial (not placeholders). Datetimes must be in the future.",
  },
  {
    section: "Discovery",
    required: "`venue_city`, `event_type`, `tags`",
    checks: "All recommended for routing and discoverability.",
  },
  {
    section: "Content",
    required: "`description` or `description_paragraphs`",
    checks: "At least one body text source for the event page.",
  },
  {
    section: "Pricing",
    required: "`pricing`",
    checks:
      "If not free, must include `amount` + `currency` + `ticketing_url`.",
  },
  {
    section: "Lineup",
    required: "`performers` or `entities` (music events only)",
    checks:
      "Music events need at least one performer or entity. Non-music events (markets, poetry, workshops) are the default — omit `is_music_event` (or set it to `false`) and the lineup checks are skipped. Entities are audited for `description`, `event_role`, and `links`.",
  },
  {
    section: "Music-only checks",
    required: "`is_music_event: true` is opt-in and engages the music gates",
    checks:
      "Defaults to `false`. Set `is_music_event: true` to engage: missing embeds, missing performers/entities, headliner-without-entity, performers-without-entities, and music-link coverage. There is no per-invocation override flag — declare the classification on the draft so a reviewer sees it. Every other check (core fields, paragraph shape, pricing, URL shape) stays active regardless.",
  },
  {
    section: "Embed URL shape",
    required: "canonical URLs in `embed_urls[]` and `entities[].links[]`",
    checks:
      "Spotify/YouTube/SoundCloud/Bandcamp/Instagram URLs must match the canonical resource path (e.g. `open.spotify.com/artist/<22-char ID>`). Search URLs (`/search/...`) and URLs with the wrong ID length or wrong host are rejected. Paste the real artist/album/track page, not a search result.",
  },
  {
    section: "Poster media content",
    required: "real event poster image (≥20 KB, ≥600×600 px, aspect ≤4:1) or video (≥100 KB)",
    checks:
      "Posters must clear a structural quality floor: image bytes ≥20 KB / video bytes ≥100 KB, shorter side ≥600 px, aspect ratio ≤4:1, sha256 not in the known-placeholder blocklist, and not reused as the primary poster on another event in the last 7 days. Publish hard-blocks; `drafts create` warns. Failures emit `code: \"poster_slop\"` with `next_action: { action: \"fix_poster\", reason, floor }`.",
  },
  {
    section: "Contradictions",
    required:
      "no field-combination contradictions across status flags, temporal ranges, pricing, music gating, entities/performers, title/venue, and description/lineup",
    checks:
      "Schema layer hard-rejects `is_cancelled && is_sold_out`, `is_cancelled && is_postponed`, and `pricing.free === true && amount > 0`. Audit layer flags overlapping datetime ranges, weekly recurring series mis-submitted as one event, free events carrying `ticketing_url`, non-music events with embeds, music events with no signal at all, entities/performers fully disjoint by name, duplicate entities and performers, entity name equal to venue name, title equal to or prefixing venue name, description containing venue name verbatim, descriptions shorter than 20 chars, description duplicating paragraph[0], lineup_text equal to title, and lineup_text carrying logistics tokens or ISO timestamps. See the `## integrity` charter section for the full rule list.",
  },
  {
    section: "Translation",
    required: "English body copy in `description` and `description_paragraphs`",
    checks:
      "`description` and each `description_paragraphs[i]` are detected as English via trigram-based language detection; non-English body blocks `publish` and warns on `drafts create`. The detector strips `*…*`, `_…_`, and `\"…\"` quoted titles before scoring so legitimate English copy that quotes a foreign album, song, or work title is not flagged. `title` and `lineup_text` are not audited — keep festival names in their source language and let setlist titles carry native work names. See the `## translation` charter section for the carve-outs.",
  },
];

export const AUDIT_DESCRIPTION =
  "Before uploading, the CLI runs a quality audit. For `publish`, audit failures block (exit code 1) unless `--force` is used. For `drafts create`, findings print as warnings but never block. Each finding includes the field path, what's missing, and a concrete action to fix it.";

export const AUDIT_EXAMPLE = `  venue_city
    No venue city provided.
    -> Set venue_city to the city where the venue is located.

  entities[0].links
    entities[0] ('DJ Nobu') has no links.
    -> Add links for DJ Nobu (e.g., [{"type": "instagram", "url": "..."}, {"type": "website", "url": "..."}]).`;

export const AUDIT_JSON_NOTE =
  'With `--json`, audit findings return `{ "audit_pass": false, "findings": [...] }` so agents can parse and fix findings programmatically. Poster-content failures emit a separate envelope: `code: "poster_slop"` with `next_action: { action: "fix_poster", reason, floor }` and a `findings[]` block of `{ vector, observed, minimum, … }` records — branch on `code` to distinguish editorial-audit blocks from poster-content rejections.';

export const PUBLISH_QUALITY_TIPS: string[] = [
  "Include every named performer as an entity with description, event_role, and at least one canonical link in links[] ({type, url}). A performers-only roster leaves People & Places empty.",
  "For music events, add one headliner embed_urls entry — Bandcamp first, then Spotify, then SoundCloud, then YouTube. Bandcamp requires the Share / Embed URL (bandcamp.com/EmbeddedPlayer/...); share URLs are rejected. Same priority applies to each musician-entity's links[] (entity links accept canonical share URLs).",
  "Add venue_city — events without a city cannot be routed or discovered.",
  "Include pricing info — users expect to know the cost. Set {free: true} or {amount: 25, currency: 'EUR'}.",
  "Add at least one tag for discoverability.",
  "Include a description or description_paragraphs — event pages need body text.",
  "For paid events, always include a ticketing_url.",
];

export const PUBLISH_MEDIA_TYPES: string[] = [
  "Images: `.jpg`, `.jpeg`, `.png`, `.webp`",
  "Videos: `.mp4`, `.mov`, `.m4v`, `.webm`",
];
