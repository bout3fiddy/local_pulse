/**
 * Single source of truth for editorial-audit rule metadata. Every audit
 * finding the runtime emits ties back to a stable `id` here; the
 * runtime audit functions in
 * `packages/lp-cli/src/lib/audit/event-draft-audit.ts` own the
 * predicate logic and call the `finding(rule_id, …)` factory which
 * looks up `inline_rule` and `charter_anchor` from this registry.
 *
 * `inline_rule` is the agent-readable distillation that ships with
 * each finding so the rule is self-teaching at the failure site.
 * `charter_anchor` resolves to a section in `CHARTER_SECTIONS`
 * (drift-tested) so the finding can deep-link into the devdocs.
 *
 * Adding a new audit function:
 *   1. Add the `AuditRule` entry here (id, charter_anchor, inline_rule).
 *   2. Have the runtime function call `finding("<id>", field, message, action)`.
 *   3. The drift test verifies registry completeness.
 */

export type AuditRuleSeverity = "block" | "warn";

export type AuditRule = {
  /** Stable, unique id. Convention: `<charter_anchor>.<rule_name>`. */
  readonly id: string;
  /** Charter section id — must match a `CHARTER_SECTIONS[i].id`. */
  readonly charter_anchor: string;
  /** Agent-readable rule statement (1–2 sentences, distilled from charter). */
  readonly inline_rule: string;
  /** Findings always block today (audit gate is uniform). The field is
   * here so a future warn-tier can be added without a registry-shape
   * migration. */
  readonly severity: AuditRuleSeverity;
};

const block = (
  id: string,
  charter_anchor: string,
  inline_rule: string,
): AuditRule => ({ id, charter_anchor, inline_rule, severity: "block" });

const warn = (
  id: string,
  charter_anchor: string,
  inline_rule: string,
): AuditRule => ({ id, charter_anchor, inline_rule, severity: "warn" });

export const AUDIT_RULES: readonly AuditRule[] = [
  // core (anchored to integrity — title placeholders and datetime
  // sanity are structural-integrity gates; the architecture section is
  // about bio-vs-event-copy and reads as unrelated to these gates) -----
  block(
    "core.title_placeholder",
    "integrity",
    "`title` must be the actual event name, not a placeholder (`test`, `tbd`, `untitled`, `todo`, `placeholder`, …) or a 3-character stub.",
  ),
  block(
    "core.no_datetime_range",
    "integrity",
    "Every event needs at least one `event_datetime_ranges[]` entry with a `{start, stop?}` pair (Amsterdam-local ISO with explicit offset).",
  ),
  block(
    "core.datetime_in_past",
    "integrity",
    "At least one `event_datetime_ranges[]` entry must start on the current day or later, or be a run that has not ended.",
  ),

  // venue ---------------------------------------------------------------
  block(
    "core.venue_placeholder",
    "venue",
    "`venue_name` must be the actual venue name, not a placeholder.",
  ),
  block(
    "discovery.no_venue_city",
    "venue",
    "Set `venue_city` to the city where the venue is located. Events without a city cannot be routed.",
  ),
  warn(
    "venue.places_unreachable",
    "venue",
    "Google Places couldn't be reached during the venue check. Re-run with a stable connection to verify venue shape.",
  ),
  block(
    "venue.places_no_match",
    "venue",
    "Google Places must find a matching venue. If your `venue_name` is a room or sub-venue, move it to `lineup_text` and use the parent venue.",
  ),
  block(
    "venue.places_different_match",
    "venue",
    "When Google Places resolves your venue to a different parent name, use the parent name as `venue_name` and move your label to `lineup_text`.",
  ),

  // discovery (anchored to tags — the `## tags` section is where the
  // charter explains how `event_type` and `venue_city` route, which is
  // why missing one breaks discovery; the `## specificity` section is
  // about prose-quality and is a misleading deep-link here) -----------
  block(
    "discovery.no_event_type",
    "tags",
    "Set `event_type` (e.g. `concert`, `club night`, `festival`, `exhibition`, `food event`, `market`).",
  ),

  // description ---------------------------------------------------------
  block(
    "content.no_intro",
    "description",
    "`description.intro` is the feed-card hook (1–2 sentences). All three description slots — `intro`, `lineup_focus`, `experience_focus` — are required.",
  ),
  block(
    "content.empty_body_slot",
    "description",
    "Each body slot — `lineup_focus` and `experience_focus` — must be populated (1–4 sentences each).",
  ),
  block(
    "content.too_many_paragraphs",
    "description",
    "The CLI input shape carries exactly two body slots: `description.lineup_focus` and `description.experience_focus`. Don't ship a third paragraph.",
  ),
  block(
    "description.intro_too_short",
    "description",
    "`description.intro` must be 1–2 sentences. One sentence is the floor.",
  ),
  block(
    "description.intro_too_long",
    "description",
    "`description.intro` caps at 2 sentences. Move surplus to `description.lineup_focus` or `description.experience_focus`.",
  ),
  block(
    "description.body_too_short",
    "description",
    "Each body slot must be 1–4 sentences. A fragment is not a body slot.",
  ),
  block(
    "description.body_too_long",
    "description",
    "Each body slot caps at 4 sentences. Split at the natural topic break or condense.",
  ),
  block(
    "description.intro_too_short_chars",
    "description",
    "`description.intro` must be at least 60 characters — a substantive sentence, not a headline.",
  ),
  block(
    "description.intro_too_few_words",
    "description",
    "`description.intro` must be at least 10 words. A title-shaped phrase is not a hook.",
  ),
  block(
    "description.intro_echoes_title",
    "description",
    "`description.intro` must add information beyond `title`. A near-duplicate of the title is not a hook.",
  ),
  block(
    "description.intro_only_performer_name",
    "description",
    "`description.intro` must be a sentence about the event, not just a performer name.",
  ),
  block(
    "description.banned_placeholder",
    "description",
    "`description.intro` cannot be a placeholder (TBA, TBC, TBD, coming soon, …). Replace with a real one-sentence hook.",
  ),
  block(
    "description.duplicates_first_paragraph",
    "description",
    "`description.intro` must be distinct from `description.lineup_focus`/`experience_focus`. The intro is a 1–2 sentence hook, not a copy of the body.",
  ),
  block(
    "description.paragraph_overlaps_intro",
    "description",
    "Each paragraph must add information `description.intro` doesn't already carry. Rewrite around a new angle (programme, lineage, room, experience) or delete it.",
  ),
  block(
    "description.contains_pricing",
    "pricing",
    "`description.intro` cannot carry ticket prices. Pricing lives in `pricing.amount` and the ticketing URL; tier breakdowns aren't displayed anywhere on the page.",
  ),
  block(
    "editorial.scraping_in_description",
    "description",
    "Description prose must never mention `scraping`. The description is for readers; how the data was sourced is workshop talk and never a legitimate user-facing word.",
  ),

  // paragraphs ----------------------------------------------------------
  block(
    "paragraphs.duplicates_lineup",
    "paragraphs",
    "Logistics (doors / start / end / room) belong in `lineup_text` and `event_datetime_ranges`, not in body paragraphs.",
  ),
  block(
    "paragraphs.too_many_year_tokens",
    "paragraphs",
    "Body paragraphs are about the event, not a performer's career history. Move year-heavy biography to `entity.description`.",
  ),
  block(
    "paragraphs.repeated_performer_name",
    "paragraphs",
    "Mention each performer once in body copy. Repeated names read as a bio, not an event description.",
  ),
  block(
    "paragraphs.banned_placeholder",
    "paragraphs",
    "Paragraphs cannot be placeholders (TBA, TBC, TBD, coming soon, …). Replace with real body copy or remove the paragraph.",
  ),
  block(
    "paragraphs.separator_in_paragraph",
    "paragraphs",
    "Banned separator characters (`·`, `|`, `–`, `—`, `•`, `/`) in paragraphs. Write sentences instead of separator-delimited fragments.",
  ),
  block(
    "paragraphs.venue_boilerplate",
    "paragraphs",
    "Body paragraphs speak the voice of the event, not the venue CMS. Drop discount-card clauses, favourites/login nudges, membership programmes, sign-in/up prompts, reservation terms — that copy belongs outside the event description.",
  ),
  block(
    "paragraphs.contains_pricing",
    "pricing",
    "Body paragraphs cannot carry ticket prices or tier breakdowns. `pricing.amount` carries the cheapest tier; the `ticketing_url` is where users see the full breakdown.",
  ),

  // voice ---------------------------------------------------------------
  block(
    "voice.banned_phrase_paragraph",
    "voice",
    "Marketing-voice phrases (`get ready`, `don't miss`, `incredible`, `legendary`, `iconic`, `mesmerizing`, …) are banned. Replace with a concrete fact (album, year, festival, collaboration).",
  ),
  block(
    "voice.banned_phrase_description",
    "voice",
    "Marketing-voice phrases (`get ready`, `don't miss`, `incredible`, `legendary`, …) are banned in `description.intro`. The hook must be specific.",
  ),
  block(
    "voice.template_echo",
    "voice",
    "Template-shaped copy (`Event at <venue>`, `<performer>.`, `<title> at <venue>`, `<venue> presents`) is reward-hack output. Rewrite with concrete detail.",
  ),
  block(
    "voice.hedging",
    "voice",
    "Hedging language (`appears`, `seems`, `likely`, `suggests`, `according to the profile`, `credited on the poster`, `shown on the poster`) reads as low-confidence sourcing. Rewrite assertively from the source — say what you know, omit what you don't.",
  ),
  block(
    "voice.banned_construction",
    "voice",
    "Banned constructions: empty superlatives (`the best`, `the greatest`, `the most important`), vague excitement (`exciting`, `thrilling`, `epic`), marketing fluff (`unique opportunity`, `exclusive event`, `must-see experience`). Replace with the specific fact (year, programme, lineage).",
  ),
  block(
    "voice.rhetorical_question",
    "voice",
    "Rhetorical questions in body copy read as marketing — the audit blocks any `?` in `description.intro` or the body slots (quoted song titles in `\"…\"` / `*…*` / `_…_` are exempt). Lead with a fact, not a question.",
  ),

  // lineup --------------------------------------------------------------
  block(
    "lineup.no_performers_or_entities",
    "performers",
    "Music events need at least one `performers[]` name or one `entities[]` row.",
  ),
  block(
    "lineup.missing_for_music_event",
    "lineup",
    "Music events need `lineup_text` — programme line, set times, support acts, or running order.",
  ),
  block(
    "lineup.banned_placeholder",
    "lineup",
    "`lineup_text` cannot be a placeholder (TBA, TBC, TBD, coming soon, …). Either fill the running order or omit the field.",
  ),
  block(
    "lineup.echoes_title",
    "lineup",
    "`lineup_text` is the running order, not the title repeated.",
  ),
  block(
    "lineup.contains_pricing",
    "lineup",
    "`lineup_text` is programme content only. Pricing lives in `pricing.amount` and the ticketing URL.",
  ),
  block(
    "lineup.venue_boilerplate",
    "lineup",
    "`lineup_text` is programme content only — no discount-card clauses, favourites/login nudges, membership programmes, sign-in/up prompts, or reservation terms. Venue policy lives outside event copy.",
  ),
  block(
    "lineup.separator_in_lineup",
    "lineup",
    "Banned separator characters (`·`, `|`, `–`, `—`, `•`, `/`) in `lineup_text`. Use newline-separated items or compact sentences.",
  ),

  // embeds --------------------------------------------------------------
  block(
    "embeds.missing_for_music_event",
    "embeds",
    "Music events need exactly one headliner embed in `embed_urls[]`. Priority: Bandcamp → Spotify → SoundCloud → YouTube.",
  ),
  block(
    "embeds.invalid_url_shape",
    "embeds",
    "Embed URLs must be canonical resource pages (e.g. `open.spotify.com/artist/<22-char ID>`). Search URLs and wrong-host URLs are rejected.",
  ),
  block(
    "embeds.no_music_platform_coverage",
    "embeds",
    "`is_music_event: true` requires at least one music-platform link across `embed_urls[]` or `entities[].links[]`. `links: null` on an entity is acceptable when no canonical URL exists — do not invent one.",
  ),
  block(
    "embeds.too_many",
    "embeds",
    "Only the headliner's embed belongs in `embed_urls[]` — exactly one entry. No support-act embeds, no second platform for the same artist.",
  ),
  block(
    "embeds.url_not_found",
    "embeds",
    "Embed URL doesn't resolve. Paste the URL from the actual platform page, not from memory.",
  ),
  block(
    "embeds.url_unreachable",
    "embeds",
    "Embed URL liveness probe failed after retry. Re-run with a stable connection; transient probe failures block.",
  ),

  // entities ------------------------------------------------------------
  block(
    "entities.no_description",
    "entities",
    "Add a short bio for each entity. Entity descriptions make the event page richer.",
  ),
  block(
    "entities.no_event_role",
    "entities",
    "Set `event_role` for each entity (free-form: `headliner`, `performer`, `DJ`, `speaker`, `visual artist`, `promoter`, …).",
  ),
  warn(
    "entities.no_links",
    "entities",
    "Each entity should carry at least one link (canonical site, Spotify, Instagram, …). When the venue page links nowhere and an external lookup turns up nothing, publish proceeds — drop a warning so a future pass can complete the entity.",
  ),
  warn(
    "entities.underlinked",
    "entities",
    "Each entity should carry a description or at least one link. Both empty is a deliberate \"no online presence\" signal (DIY / hardcore / private acts) — publish proceeds with a warning rather than blocking.",
  ),
  block(
    "entities.too_many_for_performers",
    "entities",
    "`entities[]` track performers/organisers/presenters with canonical URLs — not venue rooms, source material, dead composers, or absent actors.",
  ),
  block(
    "entities.headliner_missing_for_embed",
    "entities",
    "When `embed_urls[]` carries a headliner embed, the headliner must also appear in `entities[]` with a matching `name`.",
  ),
  block(
    "entities.musician_no_music_link",
    "embeds",
    "Musicians on the bill need a music-platform link in `entities[].links[]`. Priority: Bandcamp → Spotify → SoundCloud → YouTube.",
  ),
  block(
    "entities.missing_performer_parity",
    "entities",
    "Every named performer must have a matching entity (exact `name` parity after case-fold, NFD accent-fold, and `&`/`+` ↔ `and` normalize).",
  ),

  // tags ----------------------------------------------------------------
  block(
    "discovery.no_tags",
    "tags",
    "Add at least one tag for discoverability (e.g. `techno`, `jazz`, `food`, `art`).",
  ),
  block(
    "tags.echoes_venue",
    "tags",
    "Tags must not echo `venue_name`. The platform routes by venue separately.",
  ),
  block(
    "tags.echoes_title",
    "tags",
    "Tags must not echo the event `title`. The title renders separately on every surface.",
  ),
  block(
    "tags.too_few",
    "tags",
    "Need at least 3 tags. Avoid duplicates of `venue_city` and `event_type` — those route automatically.",
  ),
  block(
    "tags.echo_only_routing",
    "tags",
    "Tags must include at least one signal beyond `venue_city`/`event_type`. Add a genre/mood/scene/community tag.",
  ),
  block(
    "tags.shape",
    "tags",
    "Tags must be lowercase and have no leading `#`. The platform routes on the literal value; uppercase or hashtag forms split discovery.",
  ),

  // pricing -------------------------------------------------------------
  block(
    "pricing.missing",
    "pricing",
    "Add `pricing` with `{free: true}` or `{free: false, amount, currency}`. Users expect to know the cost.",
  ),
  block(
    "pricing.free_with_amount",
    "pricing",
    "Free events should not carry a non-zero `amount`. Drop `pricing.amount` or set `free: false`.",
  ),
  block(
    "pricing.paid_amount_zero",
    "pricing",
    "Paid events must have a non-zero `amount`. If actually free, set `free: true`.",
  ),
  block(
    "pricing.paid_no_amount",
    "pricing",
    "Paid events must include `pricing.amount`.",
  ),
  block(
    "pricing.no_currency",
    "pricing",
    "Paid events must include `pricing.currency` (e.g. `EUR`, `USD`, `GBP`).",
  ),
  block(
    "pricing.no_ticketing_url",
    "pricing",
    "Paid events must include `ticketing_url` — the page where users buy tickets.",
  ),

  // translation ---------------------------------------------------------
  block(
    "translation.description_not_english",
    "translation",
    "`description.intro` must be in English. Proper names, song/album titles, opus numbers, and short quoted phrases are exempt.",
  ),
  block(
    "translation.paragraph_not_english",
    "translation",
    "Each paragraph must be in English. Proper names, song/album titles, opus numbers, and short quoted phrases are exempt.",
  ),
  block(
    "translation.lineup_not_english",
    "translation",
    "`lineup_text` must be in English. Proper names, song/album titles, opus numbers, and short quoted phrases are exempt.",
  ),

  // integrity -----------------------------------------------------------
  block(
    "integrity.postponed_and_sold_out",
    "integrity",
    "An event marked `is_postponed: true` cannot also be `is_sold_out: true` for the new date.",
  ),
  block(
    "integrity.range_overlap",
    "integrity",
    "Datetime ranges must be disjoint. A multi-day festival uses one range per distinct day.",
  ),
  block(
    "integrity.recurring_series_in_one_draft",
    "integrity",
    "A weekly recurring series must be split into one draft per occurrence so users can discover, save, and share specific dates.",
  ),
  block(
    "integrity.free_with_ticketing_url",
    "integrity",
    "Free events should not carry `ticketing_url`. Drop the URL or set `pricing: { free: false }` for registration-gated events.",
  ),
  block(
    "integrity.non_music_with_embeds",
    "integrity",
    "`is_music_event: false` paired with `embed_urls[]` is contradictory. Either set `is_music_event: true` or remove the embeds.",
  ),
  block(
    "integrity.music_without_signal",
    "integrity",
    "`is_music_event: true` requires at least one of: `performers[]`, `entities[]`, or `embed_urls[]`.",
  ),
  block(
    "integrity.entity_performer_disjoint",
    "integrity",
    "`entities[]` and `performers[]` must share at least one name (after case + accent + `&`/`+` ↔ `and` normalize).",
  ),
  block(
    "integrity.entity_duplicate_by_type_name",
    "integrity",
    "Duplicate entities by (`name`, `entity_type`) must be merged — combine `description`, `event_role`, and `links[]`.",
  ),
  block(
    "integrity.duplicate_performers",
    "integrity",
    "Duplicate `performers[]` entries are not allowed (case-folded equality).",
  ),
  block(
    "integrity.entity_name_equals_venue",
    "integrity",
    "An entity's `name` cannot equal `venue_name`. The venue is not a performer entity.",
  ),
  block(
    "integrity.title_equals_venue",
    "integrity",
    "`title` cannot equal `venue_name`. Set `title` to the event's actual name.",
  ),
  block(
    "integrity.title_prefixes_venue",
    "integrity",
    "`title` cannot prefix the venue name (`<venue> — `, `<venue>: `, `<venue> @ `). The venue renders separately.",
  ),
  block(
    "integrity.description_contains_venue",
    "integrity",
    "`description.intro` cannot contain `venue_name` verbatim. The venue renders separately on every surface.",
  ),
  block(
    "integrity.description_equals_first_paragraph",
    "integrity",
    "`description.intro` cannot be byte-identical to `description_paragraphs[0]`.",
  ),
  block(
    "integrity.lineup_equals_title",
    "integrity",
    "`lineup_text` cannot equal `title`. Lineup is the running order, not the title repeated.",
  ),
  block(
    "integrity.lineup_has_logistics",
    "integrity",
    "`lineup_text` must not contain logistics tokens (`doors`/`start`/`end`) or ISO timestamps. Logistics belong in `event_datetime_ranges`.",
  ),
  block(
    "integrity.entity_music_link_with_non_music",
    "integrity",
    "`is_music_event: false` paired with a music-platform URL in `entities[].links[]` is contradictory.",
  ),
  block(
    "integrity.prose_music_link_with_non_music",
    "integrity",
    "`is_music_event: false` paired with a music-platform URL in prose (`description`, paragraphs, `lineup_text`) is contradictory.",
  ),
];

const RULES_BY_ID = new Map<string, AuditRule>(AUDIT_RULES.map((r) => [r.id, r]));

/** Lookup by id. Throws if the id isn't registered — adding a new
 * `finding(...)` call without a registry entry is a programmer error,
 * caught at first invocation. */
export function getAuditRule(id: string): AuditRule {
  const rule = RULES_BY_ID.get(id);
  if (!rule) {
    throw new Error(
      `Unknown audit rule id '${id}'. Add an entry to AUDIT_RULES in libs/api-contracts/src/audit/rules.ts.`,
    );
  }
  return rule;
}

/** True when `id` matches a registered rule. Equivalent to
 * `RULES_BY_ID.has(id)`; named for use at finding-emit sites. */
export function isAuditRuleId(id: string): boolean {
  return RULES_BY_ID.has(id);
}

/** Charter anchors referenced by at least one rule — used by drift tests
 * to verify every anchor resolves to a `CHARTER_SECTIONS` entry. */
export function auditRuleCharterAnchors(): readonly string[] {
  return Array.from(new Set(AUDIT_RULES.map((r) => r.charter_anchor)));
}
