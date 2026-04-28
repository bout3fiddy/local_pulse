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
    checks:
      "`venue_city` and `event_type` route the event. `tags` need at least 3 entries with at least one tag that is neither `venue_city` nor `event_type` after normalization (an `[\"amsterdam\", \"concert\"]` shape on a concert in Amsterdam fails because it adds nothing beyond what the event already declares).",
  },
  {
    section: "Content",
    required: "`description.intro`, `description.lineup_focus`, `description.experience_focus` (all three required)",
    checks:
      "The CLI input shape carries `description` as a nested block of three named slots. `description.intro` (1–2 sentences) is the hook for feed cards and SEO snippets — must be ≥60 chars and ≥10 words and must not echo `title` or a single performer name. `description.lineup_focus` (1–4 sentences) names who is playing and why the pairing matters tonight. `description.experience_focus` (1–4 sentences) names what the night feels like — room character, audience format, time arc. The wire payload sent to the backend stays flat (`description: string` + `description_paragraphs: [lineup_focus, experience_focus]`); the CLI maps the three slots to the wire shape internally. Sentence counts are enforced via `Intl.Segmenter` (built-in ICU sentence segmentation, locale-aware).",
  },
  {
    section: "Pricing",
    required: "`pricing`",
    checks:
      "If not free, must include `amount` + `currency` + `ticketing_url`.",
  },
  {
    section: "Lineup",
    required: "`performers` and `entities` with exact name parity; lineup_text is checked for placeholders + template echoes",
    checks:
      "Music events need at least one performer or entity. When `performers[]` is populated, every named performer must have a matching entity in `entities[].name` under exact equality after a content-agnostic normalize pass (case-fold, NFD accent-fold, `&`/`+` ↔ `and`, whitespace collapse). No vocabulary lists, no fuzzy thresholds, no scene-specific prefix stripping — if a performer is listed as \"DJ Aizy\" the entity name is \"DJ Aizy\", not \"Aizy\"; that mirroring is the editorial discipline. `links: null` on the entity is acceptable when no canonical URL exists for that performer — the rule is presence + name parity, not link coverage. lineup_text is rejected when it equals a banned placeholder (TBA, TBC, TBD, \"Coming soon\", \"Lineup TBA\", …), when it echoes the title (≥90% token overlap), or when it matches a template-echo shape (\"Event at <venue>\", \"<performer>.\", \"<title> at <venue>\"). Entities are audited for description, event_role, and links.",
  },
  {
    section: "Music-only checks",
    required: "`is_music_event: true` is opt-in and engages the music gates",
    checks:
      "Defaults to `false`. Set `is_music_event: true` to engage: missing embeds, missing performers/entities, headliner-without-entity, and music-link coverage. There is no per-invocation override flag — declare the classification on the draft so a reviewer sees it. Evidence consistency is also enforced: `is_music_event: false` paired with a music-platform URL in `entities[].links[]`, `description`, `description_paragraphs[]`, or `lineup_text` blocks publish (top-level `embed_urls[]` is covered by the contradiction layer). Either set `is_music_event: true` and satisfy the music checks, or remove the music-platform evidence.",
  },
  {
    section: "Embed URL shape",
    required: "canonical URLs in `embed_urls[]` and `entities[].links[]`",
    checks:
      "Spotify/YouTube/SoundCloud/Bandcamp/Instagram URLs must match the canonical resource path (e.g. `open.spotify.com/artist/<22-char ID>`). Search URLs (`/search/...`) and URLs with the wrong ID length or wrong host are rejected. Paste the real artist/album/track page, not a search result.",
  },
  {
    section: "Embed liveness + coverage",
    required: "every shape-valid embed URL probed; ≥1 music platform populated for music events",
    checks:
      "Liveness runs on every audit-running surface — YouTube via public oEmbed (returns 404 for fabricated IDs that direct watch URLs would render as 200), Spotify and SoundCloud via oEmbed, Bandcamp via HEAD on the share URL. There is no `--check-links` opt-in. Transient failures (timeout, 429, 5xx) retry once with backoff; if still unreachable, the operation blocks with `code: \"audit_blocking\"`. The `--json` envelope carries `embed_coverage[]` — `{platform, populated, count}` per music platform — so agents see populated/empty state without the absence being a finding by itself. For `is_music_event: true`, zero populated music platforms blocks (`embed_provider_coverage_empty`); a single real Bandcamp link is enough. `links: null` on an entity is the correct response when no canonical URL exists — do not invent URLs.",
  },
  {
    section: "Poster media content",
    required: "real event poster image (≥20 KB, ≥600×600 px, aspect ≤4:1) or video (≥100 KB)",
    checks:
      "Posters must clear a structural quality floor: image bytes ≥20 KB / video bytes ≥100 KB, shorter side ≥600 px, aspect ratio ≤4:1, sha256 not in the known-placeholder blocklist, and not reused as the primary poster on another event in the last 7 days. Every audit-running surface (`events publish`, `drafts create`, `drafts edit --set`, `drafts lint --poster`) blocks on any poster finding. Failures emit `code: \"poster_slop\"` with `next_action: { action: \"fix_poster\", reason, floor }`.",
  },
  {
    section: "Contradictions",
    required:
      "no field-combination contradictions across status flags, temporal ranges, pricing, music gating, entities/performers, title/venue, and description/lineup",
    checks:
      "Schema layer hard-rejects `is_cancelled && is_sold_out`, `is_cancelled && is_postponed`, and `pricing.free === true && amount > 0`. Audit layer flags overlapping datetime ranges, weekly recurring series mis-submitted as one event, free events carrying `ticketing_url`, non-music events with embeds, music events with no signal at all, entities/performers fully disjoint by name, duplicate entities and performers, entity name equal to venue name, title equal to or prefixing venue name, description containing venue name verbatim, description duplicating paragraph[0], lineup_text equal to title, and lineup_text carrying logistics tokens or ISO timestamps. The substantiveness floor on `description` length lives in the `Content` row above. See the `## integrity` charter section for the full rule list.",
  },
  {
    section: "Translation",
    required: "English body copy in `description` and `description_paragraphs`",
    checks:
      "`description` and each `description_paragraphs[i]` are detected as English via trigram-based language detection; non-English body blocks `publish` and warns on `drafts create`. The detector strips `*…*`, `_…_`, and `\"…\"` quoted titles before scoring so legitimate English copy that quotes a foreign album, song, or work title is not flagged. `title` and `lineup_text` are not audited — keep festival names in their source language and let setlist titles carry native work names. See the `## translation` charter section for the carve-outs.",
  },
];

export const AUDIT_DESCRIPTION =
  "Every CLI surface that runs the editorial audit blocks on any finding. `events publish`, `drafts create`, `drafts edit --set`, and `drafts lint` all exit non-zero with `code: \"audit_blocking\"` (or `code: \"poster_slop\"` for poster-content failures) when findings exist. There is no per-invocation override flag — no `--force`, no `--dismiss-*`, no `--allow-warnings`, no `--reuse-poster`. Each finding includes the field path, what's missing, a concrete action to fix it, and the violated rule's inline text plus a charter-section anchor. Read-only surfaces (`drafts list`, `drafts edit <id>` without `--set`, `drafts schema`) do not run the audit.";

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
  "Populate all three description slots — `intro` (1–2 sentences), `lineup_focus` (1–4 sentences), `experience_focus` (1–4 sentences). Event pages need body text in every slot.",
  "For paid events, always include a ticketing_url.",
];

export const PUBLISH_MEDIA_TYPES: string[] = [
  "Images: `.jpg`, `.jpeg`, `.png`, `.webp`",
  "Videos: `.mp4`, `.mov`, `.m4v`, `.webm`",
];
