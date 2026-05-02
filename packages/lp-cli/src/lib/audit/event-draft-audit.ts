/**
 * Event draft quality audit — checks content sufficiency beyond schema
 * validation.
 *
 * Schema validation (`validateEventDraftData`) checks types and required
 * fields. This audit checks whether the payload has enough meaningful
 * data for a useful, publishable event page.
 *
 * Each finding ties back to a stable rule id in
 * `@localpulse/api-contracts/audit` (the `AUDIT_RULES` registry). The
 * `finding(rule_id, field, message, action)` factory looks up the
 * registered `inline_rule` + `charter_anchor` for that id and stamps
 * them on the emitted `AuditFinding`, so every finding ships with the
 * violated rule's text and a charter-section anchor — the rule is
 * self-teaching at the failure site.
 */

import {
  DATETIME_AMSTERDAM_REGEX_UNANCHORED,
  describeProviders,
  describeProvidersSlashed,
  detectEmbedProvider,
  EMBED_PROVIDERS,
  embedUrlShapeRemedyFor,
  isKnownEmbedLinkType,
  MUSIC_PLATFORMS,
  MUSIC_PROVIDER_IDS,
  parseAmsterdamDateTime,
  validateAsEntityLink,
  validateAsEventEmbed,
  type EventDraftData,
  type EventEntityDraft,
  type KnownEmbedPlatform,
} from "@localpulse/api-contracts";
import { getAuditRule } from "@localpulse/api-contracts/audit";

import {
  ENV_DISABLE_LIVENESS_PROBES,
  MUSIC_EVENT_MIN_PLATFORMS,
  probeEmbedUrlLiveness,
} from "./embed-url-liveness";
import { detectNonEnglish, stripQuotedTitles } from "./language-detection";
import { findMissingEntityCoverage } from "./name-similarity";
import { sentenceCount } from "../schema/sentences";

const MUSIC_PROVIDERS_COMMA = describeProviders({
  filter: (p) => p.category === "music",
  conjunction: "or",
});
const MUSIC_PROVIDERS_SLASHED = describeProvidersSlashed(
  (p) => p.category === "music",
);
const MUSIC_PROVIDERS_PRIORITY_ARROW = [...EMBED_PROVIDERS]
  .filter((p) => p.category === "music")
  .sort((a, b) => a.priorityInCategory - b.priorityInCategory)
  .map((p) => p.displayName)
  .join(" → ");

export type AuditFinding = {
  field: string;
  message: string;
  action: string;
  /** Stable id from `AUDIT_RULES` (api-contracts). Required — every
   * emitted finding maps to a registry entry. */
  rule_id: string;
  /** Agent-readable rule statement, populated from the registry by the
   * `finding()` factory. Ships with every finding so the rule is
   * self-teaching at the failure site. */
  inline_rule: string;
  /** Charter section id (matches `CHARTER_SECTIONS[i].id`). Lets
   * downstream renderers deep-link the finding to the devdocs charter. */
  charter_anchor: string;
  /** Severity tier from the registry. `"block"` findings fail the
   * audit gate (non-zero exit, publish blocked); `"warn"` findings
   * surface as advisories (still printed, still pointed at the
   * charter, but exit code stays 0). */
  severity: "block" | "warn";
  /** Auxiliary structured data the rule wants to surface alongside the
   * prose — e.g. `{missing_entities: ["Aizy", "Fabel"]}` from the
   * name-parity rule. Flows through `--json` envelopes verbatim so
   * agents can map the finding back to specific input items without
   * parsing the message text. */
  data?: Record<string, unknown>;
};

/** Per-music-platform populated/empty signal surfaced as envelope
 * structured data (not a finding). Agents read this to see which
 * canonical platforms the draft populates without it being prescriptive. */
export type EmbedProviderCoverage = {
  platform: KnownEmbedPlatform;
  populated: boolean;
  count: number;
};

export type AuditResult = {
  /** True when no `severity: "block"` finding was emitted. Advisory
   * findings (`severity: "warn"`) do not flip `pass` to `false`. */
  pass: boolean;
  /** Blocking findings — these fail the audit gate. */
  findings: AuditFinding[];
  /** Advisory findings — these print but do not block exit. */
  advisories: AuditFinding[];
};

/**
 * Result shape for network-bound audits. The `warnings[]` channel is
 * load-bearing for `checkVenueWithPlaces` (Places API transients
 * surface there as `check_warnings[]` instead of blocking — Places is
 * a third-party probe, not an editorial gate). `auditEmbedUrlLiveness`
 * always returns an empty `warnings` array since transient probe
 * failures became blocking findings.
 */
export type LivenessAuditResult = AuditResult & {
  /** Places-API transients (and equivalents) — informational only,
   * never blocks. Distinct from `advisories[]` (which carry warn-tier
   * editorial findings). */
  warnings: AuditFinding[];
};

const PLACEHOLDER_PATTERNS = /^(test|tbd|untitled|placeholder|todo|xxx|asdf|temp)$/i;

// ---------------------------------------------------------------------------
// Substantiveness thresholds.
//
// These constants close the "any non-empty string passes" reward-hack on
// description / paragraphs / lineup / tags. Exported so the charter
// (`draft-quality.md`), `/dev` devdocs, and the `x-localpulse-audit`
// schema annotations all cite the same numbers and can't drift from the
// runtime audit.
// ---------------------------------------------------------------------------

export const MIN_DESCRIPTION_CHARS = 60;
export const MIN_DESCRIPTION_WORDS = 10;
export const MIN_TAGS_COUNT = 3;

// Three-slot description shape (`description.intro` + two body slots).
// Schema enforces the same caps at parse time; audit re-runs them so
// `drafts edit --set description_paragraphs=[…]` (which bypasses the
// input schema) cannot escape the contract.
export const INTRO_MIN_SENTENCES = 1;
export const INTRO_MAX_SENTENCES = 2;
export const BODY_MIN_SENTENCES = 1;
export const BODY_MAX_SENTENCES = 4;
export const REQUIRED_DESCRIPTION_PARAGRAPHS = 2;
const BODY_SLOT_NAMES = [
  "description.lineup_focus",
  "description.experience_focus",
] as const;

export const BANNED_LINEUP_PLACEHOLDERS = [
  "tba",
  "tbc",
  "tbd",
  "to be announced",
  "coming soon",
  "more info soon",
  "details tba",
  "lineup tba",
  "artists tba",
] as const;

/**
 * Build an `AuditFinding` tagged with a registry rule id. The factory
 * looks up `inline_rule` + `charter_anchor` from `AUDIT_RULES` and
 * attaches them, so every finding the runtime emits ships the violated
 * rule's text alongside the immediate message + action. Throws if
 * `rule_id` isn't registered — adding a new finding without a registry
 * entry is a programmer error, caught at first invocation.
 */
export function finding(
  rule_id: string,
  field: string,
  message: string,
  action: string,
  data?: Record<string, unknown>,
): AuditFinding {
  const rule = getAuditRule(rule_id);
  return {
    field,
    message,
    action,
    rule_id,
    inline_rule: rule.inline_rule,
    charter_anchor: rule.charter_anchor,
    severity: rule.severity,
    ...(data != null ? { data } : {}),
  };
}

/** Split a mixed list of findings by `severity` so the gate and the
 * renderer don't have to filter at every consumer site. */
function partitionFindings(all: AuditFinding[]): {
  blocking: AuditFinding[];
  advisories: AuditFinding[];
} {
  const blocking: AuditFinding[] = [];
  const advisories: AuditFinding[] = [];
  for (const f of all) {
    (f.severity === "warn" ? advisories : blocking).push(f);
  }
  return { blocking, advisories };
}

/** Combine blocking findings + advisories into one list for renderers
 * that surface the full picture (summary card, lint output). Defined
 * here so consumers don't re-implement the spread at every site. */
export function allAuditFindings(audit: {
  findings: readonly AuditFinding[];
  advisories: readonly AuditFinding[];
}): AuditFinding[] {
  return [...audit.findings, ...audit.advisories];
}

export function auditEventDraftData(data: EventDraftData): AuditResult {
  const all = [
    ...auditCoreFields(data),
    ...auditDiscoverability(data),
    ...auditContent(data),
    ...auditPricing(data),
    ...auditLineup(data),
    ...auditEntities(data),
    ...auditDescriptionIntroShape(data),
    ...auditDescriptionBodyShape(data),
    ...auditLanguage(data),
    ...auditDescriptionDuplication(data),
    ...auditLogisticsDuplication(data),
    ...auditBannedVoice(data),
    ...auditBannedHedging(data),
    ...auditBannedConstructions(data),
    ...auditRhetoricalQuestions(data),
    ...auditVenueBoilerplate(data),
    ...auditUnderlinkedEntities(data),
    ...auditEntityPerformerRatio(data),
    ...auditEmbedPresence(data),
    ...auditEmbedProviderCoverage(data),
    ...auditTagEchoes(data),
    ...auditSeparatorCharacters(data),
    ...auditBiographicalDensity(data),
    ...auditDescriptionParagraphSemanticOverlap(data),
    ...auditPricingInProse(data),
    ...auditLineupPresence(data),
    ...auditMultipleEmbeds(data),
    ...auditHeadlinerEntityCoverage(data),
    ...auditEntityMusicLinkCoverage(data),
    ...auditEmbedUrlShapes(data),
    // Substantiveness audits — close the "any non-empty string passes"
    // reward-hack on description / paragraphs / lineup / tags, ungate the
    // participant-entity invariant from `is_music_event`, and enforce
    // music-evidence consistency in entity links + prose URLs.
    ...auditDescriptionSubstance(data),
    ...auditScrapingLeak(data),
    ...auditLineupPlaceholders(data),
    ...auditLineupTemplateEcho(data),
    ...auditTagSubstance(data),
    ...auditParticipantEntityCoverage(data),
    ...auditMusicEvidenceConsistency(data),
    ...auditContradictions(data),
  ];
  const { blocking, advisories } = partitionFindings(all);
  return { pass: blocking.length === 0, findings: blocking, advisories };
}

interface EmbedUrlTarget {
  readonly fieldPath: string;
  readonly url: string;
  readonly platform: KnownEmbedPlatform;
  /** Where this URL lives — the registry validates each context differently. */
  readonly context: "event_embed" | "entity_link";
}

/** Flatten every `(fieldPath, url, platform, context)` the audits care
 * about: top-level `embed_urls[]` + each entity link whose `type` is a
 * known platform. Entity links with an unknown `type` (`website`,
 * `tickets`, …) stay free-form and aren't enumerated here. */
function collectEmbedUrlTargets(data: EventDraftData): EmbedUrlTarget[] {
  const targets: EmbedUrlTarget[] = [];
  for (const [index, embed] of (data.embed_urls ?? []).entries()) {
    targets.push({
      fieldPath: `embed_urls[${index}].url`,
      url: embed.url,
      platform: embed.platform as KnownEmbedPlatform,
      context: "event_embed",
    });
  }
  for (const [entityIdx, entity] of (data.entities ?? []).entries()) {
    for (const [linkIdx, link] of (entity.links ?? []).entries()) {
      if (!isKnownEmbedLinkType(link.type)) continue;
      targets.push({
        fieldPath: `entities[${entityIdx}].links[${linkIdx}].url`,
        url: link.url,
        platform: link.type.trim().toLowerCase() as KnownEmbedPlatform,
        context: "entity_link",
      });
    }
  }
  return targets;
}

function validateForContext(
  url: string,
  platform: KnownEmbedPlatform,
  context: "event_embed" | "entity_link",
) {
  return context === "event_embed"
    ? validateAsEventEmbed(url, platform)
    : validateAsEntityLink(url, platform);
}

/**
 * Network-bound audit: probes each shape-valid embed URL against the
 * platform's verification endpoint (oEmbed for Spotify / SoundCloud /
 * YouTube; HEAD for Bandcamp). Catches fabricated IDs that pass shape.
 *
 * Both `not_found` and `unreachable_transient` are blocking findings —
 * the latter retries once with backoff before surfacing (handled in
 * `probeEmbedUrlLiveness`). The `warnings[]` channel is gone; under
 * the no-warn-only contract, soft tiers reward-hack into routine
 * ingest. Skips URLs that already failed shape validation —
 * {@link auditEmbedUrlShapes} flagged those.
 */
export async function auditEmbedUrlLiveness(data: EventDraftData): Promise<LivenessAuditResult> {
  // Test-only escape hatch (see `ENV_DISABLE_LIVENESS_PROBES`).
  // Honoured ONLY when the process is also running under
  // `NODE_ENV=test` — `bun test` sets that automatically, production
  // CLI invocations do not. A user / agent setting just
  // `LP_DISABLE_LIVENESS_PROBES=1` in a real shell does NOT bypass
  // the gate; embed liveness has no opt-out.
  if (
    process.env.NODE_ENV === "test" &&
    process.env[ENV_DISABLE_LIVENESS_PROBES] === "1"
  ) {
    return { pass: true, findings: [], advisories: [], warnings: [] };
  }
  const findings: AuditFinding[] = [];
  const probes = collectEmbedUrlTargets(data)
    .filter(({ url, platform, context }) =>
      validateForContext(url, platform, context).ok,
    )
    .map(({ fieldPath, url, platform }) =>
      probeEmbedUrlLiveness(url, platform).then((verdict) => {
        if (verdict.ok) return;
        if (verdict.reason === "not_found") {
          findings.push(
            finding(
              "embeds.url_not_found",
              fieldPath,
              `${platform} URL doesn't resolve: ${url}`,
              `Liveness probe returned no resource${verdict.detail ? ` (${verdict.detail})` : ""}. The ID is shape-valid but not a real artist/track/video. Paste the URL from the actual ${platform} page, not from memory.`,
            ),
          );
          return;
        }
        findings.push(
          finding(
            "embeds.url_unreachable",
            fieldPath,
            `${platform} liveness probe unreachable after retry: ${url}`,
            `Network error: ${verdict.detail ?? "unreachable"}. The probe retries once with backoff; if it still cannot reach the platform, the operation blocks. Re-run with a stable connection.`,
          ),
        );
      }),
    );

  await Promise.all(probes);
  // `warnings[]` is preserved on the return shape for `LivenessAuditResult`
  // compatibility (venue-check uses the same type for Places transients);
  // for embed liveness it is always empty — transients are blocking
  // findings, not warnings.
  const { blocking, advisories } = partitionFindings(findings);
  return {
    pass: blocking.length === 0,
    findings: blocking,
    advisories,
    warnings: [],
  };
}

// ---------------------------------------------------------------------------
// Core fields — block-worthy if trivial
// ---------------------------------------------------------------------------

function auditCoreFields(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];

  if (data.title.trim().length <= 3 || PLACEHOLDER_PATTERNS.test(data.title.trim())) {
    findings.push(
      finding(
        "core.title_placeholder",
        "title",
        `Title "${data.title}" looks like a placeholder.`,
        "Set title to the actual event name.",
      ),
    );
  }

  if (data.venue_name.trim().length <= 2 || PLACEHOLDER_PATTERNS.test(data.venue_name.trim())) {
    findings.push(
      finding(
        "core.venue_placeholder",
        "venue_name",
        `Venue name "${data.venue_name}" looks like a placeholder.`,
        "Set venue_name to the actual venue name.",
      ),
    );
  }

  if (data.event_datetime_ranges.length === 0) {
    findings.push(
      finding(
        "core.no_datetime_range",
        "event_datetime_ranges",
        "No datetime ranges — event has no date.",
        "Add at least one `event_datetime_ranges[]` entry with a `{start, stop?}` pair.",
      ),
    );
  } else {
    const now = new Date();
    const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const hasCurrentOrFutureDate = data.event_datetime_ranges.some((range) => {
      const start = new Date(range.start);
      return start >= todayStart;
    });
    if (!hasCurrentOrFutureDate) {
      findings.push(
        finding(
          "core.datetime_in_past",
          "event_datetime_ranges",
          "All datetime ranges are in the past.",
          "Set at least one event_datetime_ranges[].start to a current or future date.",
        ),
      );
    }
  }

  return findings;
}

// ---------------------------------------------------------------------------
// Discoverability — venue_city, event_type, tags
// ---------------------------------------------------------------------------

function auditDiscoverability(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];

  if (!data.venue_city?.trim()) {
    findings.push(
      finding(
        "discovery.no_venue_city",
        "venue_city",
        "No venue city provided.",
        "Set venue_city to the city where the venue is located. Events without a city cannot be routed or discovered.",
      ),
    );
  }

  if (!data.event_type?.trim()) {
    findings.push(
      finding(
        "discovery.no_event_type",
        "event_type",
        "No event type provided.",
        "Set event_type (e.g., 'concert', 'club night', 'festival', 'exhibition', 'food event', 'market').",
      ),
    );
  }

  if (!data.tags?.length) {
    findings.push(
      finding(
        "discovery.no_tags",
        "tags",
        "No tags provided.",
        "Add at least one tag for discoverability (e.g., 'techno', 'jazz', 'food', 'art').",
      ),
    );
  }

  return findings;
}

// ---------------------------------------------------------------------------
// Content — `description` AND `description_paragraphs` are both required.
// ---------------------------------------------------------------------------

function auditContent(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  const hasDescription = !!data.description?.trim();
  const populated = (data.description_paragraphs ?? []).filter(
    (p) => p.trim().length > 0,
  );

  if (!hasDescription) {
    findings.push(
      finding(
        "content.no_intro",
        "description",
        "No `description.intro` hook provided.",
        `\`description.intro\` is the feed-card hook and SEO snippet (1–${INTRO_MAX_SENTENCES} sentences). All three description slots — \`intro\`, \`lineup_focus\`, \`experience_focus\` — are required.`,
      ),
    );
  }
  // Treat each empty paragraph slot independently so an agent sees which
  // body slot is missing — not a single generic finding for both.
  for (const [index, slot] of BODY_SLOT_NAMES.entries()) {
    const paragraph = data.description_paragraphs?.[index]?.trim() ?? "";
    if (paragraph.length === 0) {
      findings.push(
        finding(
          "content.empty_body_slot",
          `description_paragraphs[${index}]`,
          `\`${slot}\` is empty.`,
          `\`${slot}\` is required (≤${BODY_MAX_SENTENCES} sentences). All three description slots — \`intro\`, \`lineup_focus\`, \`experience_focus\` — must be populated.`,
        ),
      );
    }
  }
  if (populated.length > REQUIRED_DESCRIPTION_PARAGRAPHS) {
    // `--set description_paragraphs=[a,b,c]` (or worse) bypasses the
    // schema and ships extra body slots the renderer doesn't model.
    findings.push(
      finding(
        "content.too_many_paragraphs",
        "description_paragraphs",
        `description_paragraphs has ${populated.length} non-empty entries (required: exactly ${REQUIRED_DESCRIPTION_PARAGRAPHS} — \`lineup_focus\` and \`experience_focus\`).`,
        `The CLI input shape carries exactly two body slots: \`description.lineup_focus\` and \`description.experience_focus\`.`,
      ),
    );
  }
  return findings;
}

// ---------------------------------------------------------------------------
// Pricing — pricing object + ticketing_url
// ---------------------------------------------------------------------------

function auditPricing(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];

  if (data.pricing == null) {
    findings.push(
      finding(
        "pricing.missing",
        "pricing",
        "No pricing information provided.",
        "Add pricing with {free: true} or {free: false, amount: 25, currency: 'EUR'}. Users expect to know the cost.",
      ),
    );
    return findings;
  }

  if (data.pricing.free) {
    if (data.pricing.amount != null && data.pricing.amount > 0) {
      findings.push(
        finding(
          "pricing.free_with_amount",
          "pricing",
          "Event is marked as free but has a non-zero price amount (amount will be ignored).",
          "Remove pricing.amount or set free: false.",
        ),
      );
    }
  } else if (data.pricing.price_unknown) {
    // Price-unknown skips amount/currency checks (by definition we don't
    // know either), but the ticketing_url is still required so the user
    // can follow through to find the price.
    if (!data.ticketing_url?.trim()) {
      findings.push(
        finding(
          "pricing.no_ticketing_url",
          "ticketing_url",
          "Price-unknown event has no ticket URL.",
          "Set ticketing_url so the user can follow through to the venue's buy flow and see the actual price.",
        ),
      );
    }
  } else {
    if (data.pricing.amount != null && data.pricing.amount === 0) {
      findings.push(
        finding(
          "pricing.paid_amount_zero",
          "pricing.amount",
          "Event is marked as paid but amount is 0.",
          "Set free: true, or set amount to the actual ticket price.",
        ),
      );
    }
    if (data.pricing.amount == null) {
      findings.push(
        finding(
          "pricing.paid_no_amount",
          "pricing.amount",
          "Event is not free but has no price amount.",
          "Set pricing.amount to the ticket price (e.g., 25). If the price is genuinely undiscoverable from public pages, use `pricing.price_unknown: true` instead.",
        ),
      );
    }
    if (!data.pricing.currency) {
      findings.push(
        finding(
          "pricing.no_currency",
          "pricing.currency",
          "Event has a price but no currency.",
          "Set pricing.currency (e.g., 'EUR', 'USD', 'GBP').",
        ),
      );
    }
    if (!data.ticketing_url?.trim()) {
      findings.push(
        finding(
          "pricing.no_ticketing_url",
          "ticketing_url",
          "Paid event has no ticket URL.",
          "Set ticketing_url to the page where users can buy tickets.",
        ),
      );
    }
  }

  return findings;
}

// ---------------------------------------------------------------------------
// Scraping leak — workshop talk in user-facing prose
// ---------------------------------------------------------------------------

const SCRAPING_LEAK_REGEX = /\bscraping\b/i;
const DESCRIPTION_SLOT_FIELDS: ReadonlyArray<{
  readonly value: (data: EventDraftData) => string | null | undefined;
  readonly field: string;
  readonly label: string;
}> = [
  {
    value: (d) => d.description,
    field: "description.intro",
    label: "intro",
  },
  {
    value: (d) => d.description_paragraphs?.[0],
    field: "description.lineup_focus",
    label: "lineup_focus",
  },
  {
    value: (d) => d.description_paragraphs?.[1],
    field: "description.experience_focus",
    label: "experience_focus",
  },
];

/** Block the bare word `scraping` from any description slot. The data
 * pipeline is invisible to readers; copy that mentions it ("48
 * remaining at the time of scraping") leaks workshop state into a
 * surface that ships forever. */
function auditScrapingLeak(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  for (const slot of DESCRIPTION_SLOT_FIELDS) {
    const text = slot.value(data);
    if (!text) continue;
    if (SCRAPING_LEAK_REGEX.test(text)) {
      findings.push(
        finding(
          "editorial.scraping_in_description",
          slot.field,
          `\`description.${slot.label}\` contains the word "scraping".`,
          "Rewrite without the word `scraping`. The description is for readers; how the data was sourced (snapshot counts, scrape timestamps, etc.) is workshop state and never legitimate user-facing prose.",
        ),
      );
    }
  }
  return findings;
}

// ---------------------------------------------------------------------------
// Lineup — performers or entities
// ---------------------------------------------------------------------------

function auditLineup(data: EventDraftData): AuditFinding[] {
  // Non-music events (markets, storytelling, drag workshops, poetry) often
  // have no individual performers — the event itself is the subject. When
  // the agent declares `is_music_event: false`, skip the performer/entity
  // presence check. Music events still require at least one.
  if (!data.is_music_event) return [];

  const hasPerformers = !!data.performers?.length;
  const hasEntities = !!data.entities?.length;

  if (!hasPerformers && !hasEntities) {
    return [
      finding(
        "lineup.no_performers_or_entities",
        "performers",
        "No performers or entities provided.",
        "Add performers (string array of names) or entities (structured artist/person data). At least one makes the event page useful.",
      ),
    ];
  }
  return [];
}

// ---------------------------------------------------------------------------
// Per-entity quality
// ---------------------------------------------------------------------------

function auditEntities(data: EventDraftData): AuditFinding[] {
  if (!data.entities?.length) return [];

  const findings: AuditFinding[] = [];

  for (const [index, entity] of data.entities.entries()) {
    const label = `entities[${index}] ('${entity.name}')`;

    auditSingleEntity(entity, index, label, findings);
  }

  return findings;
}

function auditSingleEntity(
  entity: EventEntityDraft,
  index: number,
  label: string,
  findings: AuditFinding[],
): void {
  const hasNoDescription = !entity.description?.trim();
  const hasNoLinks = !entity.links || entity.links.length === 0;
  // When an entity has neither a description nor any links,
  // `auditUnderlinkedEntities` emits a single stronger finding on
  // `entities[i]` covering both gaps. Skip the per-field findings in
  // that case so a single issue doesn't produce three redundant
  // findings (description + links + combined).
  const bothMissing = hasNoDescription && hasNoLinks;

  if (hasNoDescription && !bothMissing) {
    findings.push(
      finding(
        "entities.no_description",
        `entities[${index}].description`,
        `${label} has no description.`,
        `Add a short bio or description for ${entity.name}. Entity descriptions make the event page richer.`,
      ),
    );
  }

  if (!entity.event_role?.trim()) {
    findings.push(
      finding(
        "entities.no_event_role",
        `entities[${index}].event_role`,
        `${label} has no event role.`,
        `Set event_role for ${entity.name} (e.g., 'headliner', 'performer', 'DJ', 'speaker', 'visual artist').`,
      ),
    );
  }

  if (hasNoLinks && !bothMissing) {
    findings.push(
      finding(
        "entities.no_links",
        `entities[${index}].links`,
        `${label} has no links.`,
        `Add links for ${entity.name} (e.g., [{"type": "instagram", "url": "..."}, {"type": "website", "url": "..."}]). Links help with discovery.`,
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Editorial structural audits — charter-derived, value-free
// ---------------------------------------------------------------------------
//
// These rules implement the charter in `libs/api-contracts/src/docs/draft-quality.md` without
// hardcoding any semantic allowlists on `entity_type`, `event_role`, or tag
// values (see root AGENTS.md guardrail). They check counts, length, ratios,
// and string equality against fields the draft already declares.

const LOGISTICS_OVERLAP_THRESHOLD = 0.4;
const DESCRIPTION_OVERLAP_THRESHOLD = 0.85;
const DESCRIPTION_PARAGRAPH_SEMANTIC_OVERLAP_THRESHOLD = 0.5;
const MAX_BIO_YEAR_TOKENS = 2;
// Banned separator detection. Middle-dot, pipe, en-dash, em-dash, and
// bullet are banned outright in prose — `night·club` and `Doors—21:30`
// must trip just as much as the spaced ` · ` form. The slash variant
// (` / `) keeps the surrounding-space requirement so URL paths
// (`https://example.com/page`) and idiomatic `and/or` survive.
const SEPARATOR_REGEX = /[·|–—•]|(?:^| )\/(?: |$)/;
const YEAR_REGEX = /\b(?:19|20)\d{2}\b/g;
const PRICING_REGEX = /[€$£¥]\s?\d|\b\d+[.,]\d{2}\s?(?:EUR|USD|GBP|eur|usd|gbp)\b/;

// Marketing-voice phrases. This list targets **prose style**, not classification
// values. It does NOT pattern-match `entity_type`, `event_role`, or `tags`.
//
// Buckets are split across three regexes so the agent reads a different
// `inline_rule` per category (each fix path is different):
//   - `BANNED_VOICE_REGEX`: adjectives + openers / CTAs ("get ready",
//     "incredible", "celebrated"). Fix: replace with a concrete fact.
//   - `BANNED_HEDGING_REGEX`: low-confidence sourcing ("appears",
//     "seems", "credited on the poster"). Fix: rewrite assertively.
//   - `BANNED_CONSTRUCTIONS_REGEX`: superlatives + vague excitement +
//     marketing fluff ("the best", "epic", "unique opportunity"). Fix:
//     replace with the specific fact (year, programme, lineage).
const BANNED_VOICE_REGEX =
  /\b(get ready|don't miss|do not miss|join us|experience the|prepare to be|mark your calendars?|a night to remember|like never before|not to be missed|the ultimate|a celebration of|unforgettable|incredible|amazing|magical|world-class|legendary|iconic|renowned|prestigious|electrifying|mesmerizing|captivating|stunning|breathtaking|phenomenal|spectacular|magnificent|sublime|exquisite|celebrated|elegant|illustrious|extraordinary)\b/i;
const BANNED_HEDGING_REGEX =
  /\b(appears|seems|likely|suggests|according to the profile|credited on the poster|shown on the poster)\b/i;
const BANNED_CONSTRUCTIONS_REGEX =
  /\b(the best|the greatest|the most important|exciting|thrilling|epic|unique opportunity|exclusive event|must-see experience)\b/i;
// Venue CMS boilerplate. Narrow regex — every phrase here is one the
// charter explicitly calls out (`## paragraphs`, `## lineup`). FP risk
// on `login` is acceptable: event prose rarely uses UI parlance.
const VENUE_BOILERPLATE_REGEX =
  /\b(discount card|discount-card|favourites? toast|favorites? toast|membership programmes?|sign in|sign up|reservation terms|login)\b/i;

// URLs in three flavours: `http(s)://…`, `www.…`, and bare-domain
// `<host>.<tld>/<path>` forms (agents paste `open.spotify.com/artist/abc`
// without a protocol prefix). Requiring the bare-domain branch to carry a
// trailing `/<path>` segment keeps regular abbreviations (`S.O.S.`, `2.5
// hours`) and filenames (`events.html`) from matching. The lazy `\S*?` +
// lookahead stops the URL match before a sentence terminator followed by
// whitespace / end-of-string, so a URL-adjacent period or `?` survives and
// still counts. Used by sentence counting (so `https://venue/events.html`
// doesn't inflate the count) and by `auditRhetoricalQuestions` (so a `?`
// inside a query string like `open.spotify.com/artist/abc?si=xyz` doesn't
// trip the question gate).
const URL_REGEX =
  /\b(?:https?:\/\/|www\.|[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*){1,3}\/)\S*?(?=[.!?]?(?:\s|$))/gi;

function stripUrls(text: string): string {
  return text.replace(URL_REGEX, "");
}

export function countTerminalPunctuation(paragraph: string): number {
  const matches = stripUrls(paragraph).match(/[.!?]+/g);
  return matches ? matches.length : 0;
}

export function wordCount(text: string): number {
  return text.trim().split(/\s+/).filter(Boolean).length;
}

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter((token) => token.length > 2);
}

const MIN_OVERLAP_TOKENS = 3;

type TokenOverlap = { ratio: number; tokens: string[] };

function tokenOverlap(a: string, b: string): TokenOverlap {
  const aTokens = new Set(tokenize(a));
  const bTokens = new Set(tokenize(b));
  if (aTokens.size === 0 || bTokens.size === 0) return { ratio: 0, tokens: [] };
  // Min-denominator overlap is unreliable when either side has only a
  // handful of significant tokens: a `lineup_text` of "DJ Sets" tokenizes
  // to `["sets"]` and reports 100% overlap with any paragraph containing
  // that word. Require at least MIN_OVERLAP_TOKENS on both sides before
  // trusting the signal.
  if (aTokens.size < MIN_OVERLAP_TOKENS || bTokens.size < MIN_OVERLAP_TOKENS) {
    return { ratio: 0, tokens: [] };
  }
  const intersection: string[] = [];
  for (const token of aTokens) if (bTokens.has(token)) intersection.push(token);
  const ratio = intersection.length / Math.min(aTokens.size, bTokens.size);
  return { ratio, tokens: intersection.sort() };
}

function characterOverlap(a: string, b: string): number {
  const shortA = a.replace(/\s+/g, " ").trim().toLowerCase();
  const shortB = b.replace(/\s+/g, " ").trim().toLowerCase();
  if (!shortA || !shortB) return 0;
  const shorter = shortA.length <= shortB.length ? shortA : shortB;
  const longer = shortA.length <= shortB.length ? shortB : shortA;
  // Prefix overlap is a cheap, structural proxy for substring similarity.
  let prefix = 0;
  const limit = Math.min(shorter.length, longer.length);
  while (prefix < limit && shorter[prefix] === longer[prefix]) prefix += 1;
  return prefix / shorter.length;
}

// Per-slot sentence-count enforcement on the intro slot (`wire.description`,
// = `description.intro` post-mapping). Re-runs the schema's parse-time
// check so `drafts edit --set description=…` (which bypasses the
// input schema) cannot ship a hook longer than the 1–2 sentence cap.
function auditDescriptionIntroShape(data: EventDraftData): AuditFinding[] {
  const intro = data.description?.trim();
  if (!intro) return [];
  const sentences = sentenceCount(intro);
  if (sentences >= INTRO_MIN_SENTENCES && sentences <= INTRO_MAX_SENTENCES) return [];
  if (sentences < INTRO_MIN_SENTENCES) {
    return [
      finding(
        "description.intro_too_short",
        "description",
        `\`description.intro\` has ${sentences} sentence${sentences === 1 ? "" : "s"} (min ${INTRO_MIN_SENTENCES}).`,
        `\`description.intro\` is the feed-card hook — keep it ${INTRO_MIN_SENTENCES}–${INTRO_MAX_SENTENCES} sentences.`,
      ),
    ];
  }
  return [
    finding(
      "description.intro_too_long",
      "description",
      `\`description.intro\` has ${sentences} sentences (max ${INTRO_MAX_SENTENCES}).`,
      `\`description.intro\` is the feed-card hook — keep it ${INTRO_MIN_SENTENCES}–${INTRO_MAX_SENTENCES} sentences. Move the surplus to \`description.lineup_focus\` or \`description.experience_focus\`.`,
    ),
  ];
}

// Per-slot sentence-count enforcement on the body slots. Re-runs the
// schema's parse-time check so `drafts edit --set description_paragraphs=…`
// (which bypasses the input schema) cannot ship a paragraph longer
// than the structural cap.
function auditDescriptionBodyShape(data: EventDraftData): AuditFinding[] {
  const paragraphs = data.description_paragraphs ?? [];
  const findings: AuditFinding[] = [];
  for (const [index, paragraph] of paragraphs.entries()) {
    if (!paragraph.trim()) continue;
    const sentences = sentenceCount(paragraph);
    const slot = BODY_SLOT_NAMES[index] ?? `description_paragraphs[${index}]`;
    if (sentences < BODY_MIN_SENTENCES) {
      findings.push(
        finding(
          "description.body_too_short",
          `description_paragraphs[${index}]`,
          `\`${slot}\` has ${sentences} sentence${sentences === 1 ? "" : "s"} (min ${BODY_MIN_SENTENCES}).`,
          `\`${slot}\` must be ${BODY_MIN_SENTENCES}–${BODY_MAX_SENTENCES} sentences.`,
        ),
      );
    }
    if (sentences > BODY_MAX_SENTENCES) {
      findings.push(
        finding(
          "description.body_too_long",
          `description_paragraphs[${index}]`,
          `\`${slot}\` has ${sentences} sentences (max ${BODY_MAX_SENTENCES}).`,
          `\`${slot}\` must be ${BODY_MIN_SENTENCES}–${BODY_MAX_SENTENCES} sentences. Split at the natural topic break or condense.`,
        ),
      );
    }
  }
  return findings;
}

const TRANSLATION_ACTION =
  "Rewrite this text in English (preserve proper names, song/album titles, opus numbers, and short quoted phrases per the charter).";

function auditLanguage(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  if (data.description && detectNonEnglish(data.description) === "not-en") {
    findings.push(
      finding(
        "translation.description_not_english",
        "description",
        "`description` reads as non-English. The charter requires English body copy.",
        TRANSLATION_ACTION,
      ),
    );
  }
  const paragraphs = data.description_paragraphs ?? [];
  for (const [index, paragraph] of paragraphs.entries()) {
    if (detectNonEnglish(paragraph) === "not-en") {
      findings.push(
        finding(
          "translation.paragraph_not_english",
          `description_paragraphs[${index}]`,
          "Paragraph reads as non-English. The charter requires English body copy.",
          TRANSLATION_ACTION,
        ),
      );
    }
  }
  if (data.lineup_text && detectNonEnglish(data.lineup_text) === "not-en") {
    findings.push(
      finding(
        "translation.lineup_not_english",
        "lineup_text",
        "`lineup_text` reads as non-English. The charter requires English programme copy.",
        "Translate Dutch logistics terms (aanvang, deuren, einde) and connectors (door, gevolgd door) into English. Proper names, song/album titles, and short quoted phrases are exempt.",
      ),
    );
  }
  return findings;
}

function auditSeparatorCharacters(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  const paragraphs = data.description_paragraphs ?? [];
  for (const [index, paragraph] of paragraphs.entries()) {
    if (SEPARATOR_REGEX.test(paragraph)) {
      findings.push(
        finding(
          "paragraphs.separator_in_paragraph",
          `description_paragraphs[${index}]`,
          "Inline separator character (·, |, –, —, •, /) detected.",
          "Write sentences instead of separator-delimited fragments.",
        ),
      );
    }
  }
  const lineup = data.lineup_text;
  if (lineup && SEPARATOR_REGEX.test(lineup)) {
    findings.push(
      finding(
        "lineup.separator_in_lineup",
        "lineup_text",
        "Inline separator character (·, |, –, —, •, /) detected.",
        "Use one item per line (newline-separated) or compact sentences. Never middle-dots or pipes.",
      ),
    );
  }
  return findings;
}

function auditBiographicalDensity(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  const paragraphs = data.description_paragraphs ?? [];
  const performers = (data.performers ?? [])
    .map((performer) => performer.trim())
    .filter((performer) => performer.length >= 3)
    .map((performer) => ({
      name: performer,
      pattern: new RegExp(
        `\\b${performer.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`,
        "gi",
      ),
    }));
  for (const [index, paragraph] of paragraphs.entries()) {
    const yearMatches = paragraph.match(YEAR_REGEX) ?? [];
    if (yearMatches.length > MAX_BIO_YEAR_TOKENS) {
      findings.push(
        finding(
          "paragraphs.too_many_year_tokens",
          `description_paragraphs[${index}]`,
          `Paragraph contains ${yearMatches.length} year tokens (max ${MAX_BIO_YEAR_TOKENS}) — reads as a biography.`,
          "Event description is about the event, not the performer's career history. Move biography to `entity.description` (short, structural).",
        ),
      );
      continue;
    }
    for (const { name, pattern } of performers) {
      const hits = paragraph.match(pattern) ?? [];
      if (hits.length >= 2) {
        findings.push(
          finding(
            "paragraphs.repeated_performer_name",
            `description_paragraphs[${index}]`,
            `Performer name "${name}" appears ${hits.length} times — paragraph reads as a bio.`,
            "Event description is about the event, not a performer bio. Mention the performer once and focus on the night.",
          ),
        );
        break;
      }
    }
  }
  return findings;
}

function auditDescriptionDuplication(data: EventDraftData): AuditFinding[] {
  const desc = data.description?.trim();
  const first = data.description_paragraphs?.[0]?.trim();
  if (!desc || !first) return [];
  const overlap = characterOverlap(desc, first);
  if (overlap >= DESCRIPTION_OVERLAP_THRESHOLD) {
    return [
      finding(
        "description.duplicates_first_paragraph",
        "description",
        `\`description\` overlaps ${(overlap * 100).toFixed(0)}% with \`description_paragraphs[0]\`.`,
        "`description` is a 1–2 sentence hook for feed cards and SEO snippets. Make it distinct from the paragraphs, or omit the paragraphs if you only have the hook.",
      ),
    ];
  }
  return [];
}

function auditLogisticsDuplication(data: EventDraftData): AuditFinding[] {
  const lineup = data.lineup_text?.trim();
  if (!lineup) return [];
  const paragraphs = data.description_paragraphs ?? [];
  const findings: AuditFinding[] = [];
  for (const [index, paragraph] of paragraphs.entries()) {
    const { ratio, tokens } = tokenOverlap(paragraph, lineup);
    if (ratio >= LOGISTICS_OVERLAP_THRESHOLD) {
      findings.push(
        finding(
          "paragraphs.duplicates_lineup",
          `description_paragraphs[${index}]`,
          `Paragraph shares ${(ratio * 100).toFixed(0)}% of its tokens with \`lineup_text\`.`,
          "Logistics (doors / start / end / room) belong in `lineup_text` and `event_datetime_ranges`, not in body paragraphs. Move or drop.",
          { overlap_tokens: tokens, overlap_ratio: ratio },
        ),
      );
    }
  }
  return findings;
}

function auditBannedVoice(data: EventDraftData): AuditFinding[] {
  return scanProseForRegex(data, BANNED_VOICE_REGEX, {
    paragraphRuleId: "voice.banned_phrase_paragraph",
    descriptionRuleId: "voice.banned_phrase_description",
    label: "Marketing phrase",
    action:
      "Replace with a concrete fact from the source (album title, year, festival, collaboration).",
  });
}

// Hedging language fires its own rule_id (`voice.hedging`) so the agent
// gets the assertive-rewrite teaching, not the "replace with a fact"
// teaching from the broader voice regex.
function auditBannedHedging(data: EventDraftData): AuditFinding[] {
  return scanProseForRegex(data, BANNED_HEDGING_REGEX, {
    paragraphRuleId: "voice.hedging",
    descriptionRuleId: "voice.hedging",
    label: "Hedging language",
    action:
      "Rewrite assertively from the source — say what you know, omit what you don't. Hedging reads as low-confidence sourcing.",
  });
}

function auditBannedConstructions(data: EventDraftData): AuditFinding[] {
  return scanProseForRegex(data, BANNED_CONSTRUCTIONS_REGEX, {
    paragraphRuleId: "voice.banned_construction",
    descriptionRuleId: "voice.banned_construction",
    label: "Banned construction",
    action:
      "Replace with the specific fact (year, programme, lineage). Empty superlatives, vague excitement, and marketing fluff don't earn their place.",
  });
}

// Body-slot rhetorical questions (`Ready for something special?`) read
// as marketing. Charter exempts quoted song / album titles (handled by
// `stripQuotedTitles`). URL query strings (`?id=42`) are also stripped
// so a shared Spotify / ticket link doesn't trip the gate. The cheap
// `includes("?")` guard skips both allocations for the ~90% of drafts
// with no question mark anywhere.
function hasRhetoricalQuestion(text: string): boolean {
  if (!text.includes("?")) return false;
  return stripUrls(stripQuotedTitles(text)).includes("?");
}

function auditRhetoricalQuestions(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  const desc = data.description?.trim();
  if (desc && hasRhetoricalQuestion(desc)) {
    findings.push(
      finding(
        "voice.rhetorical_question",
        "description",
        "Rhetorical question detected in `description.intro`.",
        "Lead with a fact, not a question. Quoted song / album titles in `*…*`, `_…_`, or `\"…\"` are exempt — wrap real titles so the audit ignores them.",
      ),
    );
  }
  for (const [index, paragraph] of (data.description_paragraphs ?? []).entries()) {
    const trimmed = paragraph.trim();
    if (!trimmed) continue;
    if (hasRhetoricalQuestion(trimmed)) {
      findings.push(
        finding(
          "voice.rhetorical_question",
          `description_paragraphs[${index}]`,
          "Rhetorical question detected in body slot.",
          "Lead with a fact, not a question. Quoted song / album titles in `*…*`, `_…_`, or `\"…\"` are exempt.",
        ),
      );
    }
  }
  return findings;
}

function auditVenueBoilerplate(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  for (const [index, paragraph] of (data.description_paragraphs ?? []).entries()) {
    const match = paragraph.match(VENUE_BOILERPLATE_REGEX);
    if (match) {
      findings.push(
        finding(
          "paragraphs.venue_boilerplate",
          `description_paragraphs[${index}]`,
          `Venue CMS boilerplate detected: "${match[0]}".`,
          "Body paragraphs speak the voice of the event, not the venue. Drop discount-card clauses, favourites/login nudges, membership programmes, sign-in/up prompts, reservation terms.",
        ),
      );
    }
  }
  const lineup = data.lineup_text;
  if (lineup) {
    const match = lineup.match(VENUE_BOILERPLATE_REGEX);
    if (match) {
      findings.push(
        finding(
          "lineup.venue_boilerplate",
          "lineup_text",
          `Venue CMS boilerplate detected: "${match[0]}".`,
          "`lineup_text` is programme content only. Venue policy boilerplate (discount cards, favourites/login nudges, membership programmes, reservation terms) lives outside event copy.",
        ),
      );
    }
  }
  return findings;
}

// Shared scanner so hedging + constructions don't duplicate the
// description / paragraphs branching boilerplate. Each caller picks its
// own rule_ids and `inline_rule` text via the registry.
function scanProseForRegex(
  data: EventDraftData,
  regex: RegExp,
  opts: {
    readonly paragraphRuleId: string;
    readonly descriptionRuleId: string;
    readonly label: string;
    readonly action: string;
  },
): AuditFinding[] {
  const findings: AuditFinding[] = [];
  for (const [index, paragraph] of (data.description_paragraphs ?? []).entries()) {
    const match = paragraph.match(regex);
    if (match) {
      findings.push(
        finding(
          opts.paragraphRuleId,
          `description_paragraphs[${index}]`,
          `${opts.label} detected: "${match[0]}".`,
          opts.action,
        ),
      );
    }
  }
  const desc = data.description;
  if (desc) {
    const match = desc.match(regex);
    if (match) {
      findings.push(
        finding(
          opts.descriptionRuleId,
          "description",
          `${opts.label} detected: "${match[0]}".`,
          opts.action,
        ),
      );
    }
  }
  return findings;
}

function auditUnderlinkedEntities(data: EventDraftData): AuditFinding[] {
  const entities = data.entities ?? [];
  const findings: AuditFinding[] = [];
  for (const [index, entity] of entities.entries()) {
    const hasLinks = (entity.links?.length ?? 0) > 0;
    const hasDescription = !!entity.description?.trim();
    if (!hasLinks && !hasDescription) {
      findings.push(
        finding(
          "entities.underlinked",
          `entities[${index}]`,
          `entities[${index}] ('${entity.name}') has no links and no description.`,
          `Either add a canonical link (official site, Spotify, Instagram, …) and a short structural description, or move '${entity.name}' to \`performers\` / \`lineup_text\`.`,
        ),
      );
    }
  }
  return findings;
}

function auditEntityPerformerRatio(data: EventDraftData): AuditFinding[] {
  const entities = data.entities ?? [];
  const performers = data.performers ?? [];
  const cap = Math.max(2, performers.length * 2);
  if (entities.length > cap) {
    return [
      finding(
        "entities.too_many_for_performers",
        "entities",
        `Draft has ${entities.length} entities vs ${performers.length} performers.`,
        "Entities should track performers/organisers/presenters with canonical URLs — not venue rooms, source material, dead composers, or absent actors.",
      ),
    ];
  }
  return [];
}

function auditEmbedPresence(data: EventDraftData): AuditFinding[] {
  // Embeds are music-specific. Non-music events (markets, storytelling,
  // drag workshops) should not be blocked on missing music embeds. Agent
  // opts out by setting `is_music_event: false`.
  if (!data.is_music_event) return [];

  const embeds = data.embed_urls ?? [];
  if (embeds.length === 0) {
    return [
      finding(
        "embeds.missing_for_music_event",
        "embed_urls",
        `No ${MUSIC_PROVIDERS_SLASHED} embeds.`,
        `For any event with a musician on the bill, add exactly one headliner embed. Priority order: ${MUSIC_PROVIDERS_PRIORITY_ARROW}. Declare \`is_music_event: false\` for non-music events (talks, markets, screenings) — but if you flip the flag, you must ALSO remove any music-platform URL (Spotify / SoundCloud / Bandcamp) from \`entities[].links[]\`, otherwise the next lint pass blocks on \`integrity.entity_music_link_with_non_music\`.`,
      ),
    ];
  }
  return [];
}

/**
 * Shape-validate every `embed_urls[].url`. Catches fabricated /
 * search-page / wrong-host URLs before they reach the backend.
 *
 * `entities[].links[]` are NOT shape-checked — entity links are
 * landing pages, and the embed-renderer pattern check belongs on
 * `embed_urls[]` only. Liveness still probes any entity link whose
 * URL happens to be canonical-shape; the rest fall out of the
 * filter (no oEmbed / HEAD path).
 */
function auditEmbedUrlShapes(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  for (const { fieldPath, url, platform, context } of collectEmbedUrlTargets(data)) {
    if (context === "entity_link") continue;
    const result = validateForContext(url, platform, context);
    if (result.ok) continue;
    findings.push(
      finding(
        "embeds.invalid_url_shape",
        fieldPath,
        `Invalid ${platform} URL: ${url}`,
        embedUrlShapeRemedyFor(platform, result.reason, context),
      ),
    );
  }
  return findings;
}

function auditTagEchoes(data: EventDraftData): AuditFinding[] {
  const tags = data.tags ?? [];
  if (tags.length === 0) return [];
  const venue = data.venue_name.trim().toLowerCase();
  // Word-level match against the venue name catches "melkweg" inside
  // "melkweg amsterdam" but does not flag generic taxonomy tags that
  // happen to be a substring of a venue word (e.g. tag "night" inside
  // "the knight hotel"). Blocking publish on accidental substrings was
  // forcing `--force` on legitimate tags.
  const venueWords = new Set(venue.split(/\s+/).filter(Boolean));
  const title = data.title.trim().toLowerCase();
  const findings: AuditFinding[] = [];
  for (const [index, tagRaw] of tags.entries()) {
    const tag = tagRaw.trim().toLowerCase();
    if (!tag) continue;
    if (venue && (tag === venue || venueWords.has(tag))) {
      findings.push(
        finding(
          "tags.echoes_venue",
          `tags[${index}]`,
          `Tag "${tagRaw}" echoes the venue name ("${data.venue_name}").`,
          "Venue names pollute discovery. Drop the tag.",
        ),
      );
      continue;
    }
    if (title && tag === title) {
      findings.push(
        finding(
          "tags.echoes_title",
          `tags[${index}]`,
          `Tag "${tagRaw}" echoes the event title.`,
          "Event titles pollute discovery. Drop the tag.",
        ),
      );
    }
  }
  return findings;
}

/**
 * Per-music-platform coverage across `embed_urls[]` and
 * `entities[].links[]`. Returns one entry per platform in the
 * registry's priority order — agents see exactly which canonicals are
 * populated and which are empty.
 */
export function computeEmbedCoverage(data: EventDraftData): EmbedProviderCoverage[] {
  const counts = new Map<KnownEmbedPlatform, number>(
    MUSIC_PLATFORMS.map((p) => [p, 0] as const),
  );
  const bump = (platform: string): void => {
    if (!MUSIC_PROVIDER_IDS.has(platform as KnownEmbedPlatform)) return;
    const id = platform as KnownEmbedPlatform;
    counts.set(id, (counts.get(id) ?? 0) + 1);
  };
  for (const embed of data.embed_urls ?? []) bump(embed.platform);
  for (const entity of data.entities ?? []) {
    for (const link of entity.links ?? []) {
      if (!isKnownEmbedLinkType(link.type)) continue;
      bump(link.type.trim().toLowerCase());
    }
  }
  return MUSIC_PLATFORMS.map((platform) => {
    const count = counts.get(platform) ?? 0;
    return { platform, populated: count > 0, count };
  });
}

/** Block when `is_music_event: true` and zero music-platform coverage
 * exists across embeds and entity links. The threshold is
 * `MUSIC_EVENT_MIN_PLATFORMS` (≥1) — one Bandcamp link is enough; the
 * rule is not a per-platform quota. */
function auditEmbedProviderCoverage(data: EventDraftData): AuditFinding[] {
  if (!data.is_music_event) return [];
  const coverage = computeEmbedCoverage(data);
  const populated = coverage.filter((c) => c.populated).length;
  if (populated >= MUSIC_EVENT_MIN_PLATFORMS) return [];
  return [
    finding(
      "embeds.no_music_platform_coverage",
      "embed_urls",
      `\`is_music_event: true\` but no music-platform link populated across {${MUSIC_PLATFORMS.join(", ")}}.`,
      `Music events must populate at least ${MUSIC_EVENT_MIN_PLATFORMS} of {${MUSIC_PLATFORMS.join(", ")}} via \`embed_urls[]\` or \`entities[].links[]\`. Priority order: ${MUSIC_PROVIDERS_PRIORITY_ARROW}. \`links: null\` on an entity is acceptable when no canonical URL exists for that performer; do not invent URLs to satisfy the rule.`,
    ),
  ];
}

function auditMultipleEmbeds(data: EventDraftData): AuditFinding[] {
  const embeds = data.embed_urls ?? [];
  if (embeds.length <= 1) return [];
  return [
    finding(
      "embeds.too_many",
      "embed_urls",
      `Draft has ${embeds.length} embeds.`,
      "Only the headliner's embed belongs here — exactly one entry. No support-act embeds, no second platform for the same artist. Pick Spotify or SoundCloud based on which carries richer, more recent material.",
    ),
  ];
}

function auditHeadlinerEntityCoverage(data: EventDraftData): AuditFinding[] {
  if (!data.is_music_event) return [];
  const performers = (data.performers ?? []).map((p) => p.trim()).filter(Boolean);
  const embeds = data.embed_urls ?? [];
  const entities = data.entities ?? [];
  if (performers.length === 0) return [];
  if (entities.length > 0) return [];
  if (embeds.length === 0) return [];

  const headliner = performers[0] ?? "the headliner";
  const embedUrl = embeds[0]?.url;
  const embedHint = embedUrl ? ` (like the embed URL \`${embedUrl}\`)` : "";
  return [
    finding(
      "entities.headliner_missing_for_embed",
      "entities",
      `Headliner "${headliner}" has an \`embed_urls\` entry but no matching \`entities\` row.`,
      `The People & Places section on the event page is driven by \`entities\`. If you have a canonical link for a performer${embedHint}, promote them to an entity with that link — entities carry richer metadata than a bare \`performers\` name.`,
    ),
  ];
}

function auditLineupPresence(data: EventDraftData): AuditFinding[] {
  // `lineup_text` = programme / running order, a music-first concept.
  // Non-music events (markets, poetry, workshops) don't have a "lineup".
  // Skip the presence check when `is_music_event: false`. Agents with a
  // real running order can still fill it in; we just don't require it.
  if (!data.is_music_event) return [];
  if (data.lineup_text?.trim()) return [];
  return [
    finding(
      "lineup.missing_for_music_event",
      "lineup_text",
      "No `lineup_text` provided.",
      "`lineup_text` renders as the Program section on the event page. Add a short programme line — running order, set times, support acts, or composer/work list. Keep logistics minimal and never fold in pricing.",
    ),
  ];
}

// Charter `## pricing`: "Do NOT pack tier differences into `lineup_text`,
// `description_paragraphs`, or `description`." All three fields share the
// same predicate (`PRICING_REGEX`) but emit field-specific rule_ids so
// agents see which slot is dirty.
const PRICING_FIELDS: ReadonlyArray<{
  readonly field: "lineup_text" | "description";
  readonly rule_id: string;
  readonly action: string;
}> = [
  {
    field: "lineup_text",
    rule_id: "lineup.contains_pricing",
    action:
      "`lineup_text` is programme content only. `pricing.amount` carries the cheapest tier; other tiers are not displayed on the event page anywhere — the ticketing URL is where users see the breakdown. Remove the price line.",
  },
  {
    field: "description",
    rule_id: "description.contains_pricing",
    action:
      "`description.intro` is the feed-card hook, not a price line. `pricing.amount` carries the cheapest tier; the ticketing URL has the full breakdown.",
  },
];

function auditPricingInProse(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  for (const { field, rule_id, action } of PRICING_FIELDS) {
    const value = data[field]?.trim();
    if (!value) continue;
    const match = value.match(PRICING_REGEX);
    if (!match) continue;
    findings.push(
      finding(
        rule_id,
        field,
        `Pricing detected in \`${field}\` ("${match[0]}").`,
        action,
      ),
    );
  }
  for (const [index, paragraph] of (data.description_paragraphs ?? []).entries()) {
    const trimmed = paragraph.trim();
    if (!trimmed) continue;
    const match = trimmed.match(PRICING_REGEX);
    if (!match) continue;
    findings.push(
      finding(
        "paragraphs.contains_pricing",
        `description_paragraphs[${index}]`,
        `Pricing detected in body slot ("${match[0]}").`,
        "Body paragraphs cannot carry ticket prices. `pricing.amount` carries the cheapest tier; the ticketing URL has the full breakdown.",
      ),
    );
  }
  return findings;
}

function auditDescriptionParagraphSemanticOverlap(data: EventDraftData): AuditFinding[] {
  const description = data.description?.trim();
  const paragraphs = data.description_paragraphs ?? [];
  if (!description || paragraphs.length === 0) return [];
  const findings: AuditFinding[] = [];
  for (const [index, paragraph] of paragraphs.entries()) {
    const { ratio, tokens } = tokenOverlap(description, paragraph);
    if (ratio >= DESCRIPTION_PARAGRAPH_SEMANTIC_OVERLAP_THRESHOLD) {
      findings.push(
        finding(
          "description.paragraph_overlaps_intro",
          `description_paragraphs[${index}]`,
          `Paragraph shares ${(ratio * 100).toFixed(0)}% of its content tokens with \`description\`.`,
          "Paragraphs must add information the hook doesn't already carry. Rewrite around a new angle (programme, lineage, room, experience) or delete the paragraph.",
          { overlap_tokens: tokens, overlap_ratio: ratio },
        ),
      );
    }
  }
  return findings;
}

function entityHasMusicPlatformLink(entity: EventEntityDraft): boolean {
  return (entity.links ?? []).some((link) => urlContainsMusicProvider(link.url));
}

function auditEntityMusicLinkCoverage(data: EventDraftData): AuditFinding[] {
  if (!data.is_music_event) return [];
  const entities = data.entities ?? [];
  if (entities.length === 0) return [];
  // Use the event-level embed as the signal that this is a music event.
  // If the event has a music-platform embed, each entity **on the bill**
  // should carry a music-platform link.
  const embeds = data.embed_urls ?? [];
  const eventIsMusical = embeds.some((embed) => MUSIC_PROVIDER_IDS.has(embed.platform));
  if (!eventIsMusical) return [];
  // Scope to "bill" entities only — structurally identified as entities whose
  // `name` also appears in `performers[]`. Entities are free-form (may be
  // venues, promoters, places), so blanket-enforcing music links on every
  // linked entity produces false positives for non-musician rows. Matching
  // against `performers` keeps the check value-free (no taxonomy allowlists
  // on `entity_type` / `event_role`) while still targeting the musicians
  // the charter expects to carry a Spotify/SoundCloud/YouTube link.
  const billNames = new Set(
    (data.performers ?? [])
      .map((performer) => performer.trim().toLowerCase())
      .filter(Boolean),
  );
  if (billNames.size === 0) return [];
  const findings: AuditFinding[] = [];
  for (const [index, entity] of entities.entries()) {
    if (!billNames.has(entity.name.trim().toLowerCase())) continue;
    const hasAnyLink = (entity.links?.length ?? 0) > 0;
    const hasNoDescription = !entity.description?.trim();
    // `auditUnderlinkedEntities` already emits a single combined finding at
    // `entities[${index}]` when BOTH description and links are empty — skip
    // that case here so we don't pile a second finding at the same field.
    // A musician with a description but no links, however, escapes that
    // combined finding and must be flagged with the stronger music-platform
    // guidance (not just the generic "add any link" from `auditSingleEntity`).
    if (!hasAnyLink && hasNoDescription) continue;
    if (hasAnyLink && entityHasMusicPlatformLink(entity)) continue;
    findings.push(
      finding(
        "entities.musician_no_music_link",
        `entities[${index}].links`,
        hasAnyLink
          ? `entities[${index}] ('${entity.name}') has links but none point to ${MUSIC_PROVIDERS_COMMA}.`
          : `entities[${index}] ('${entity.name}') is on the bill but has no links — musicians need a ${MUSIC_PROVIDERS_COMMA} link.`,
        `Add a music-platform link for ${entity.name}. Priority: ${MUSIC_PROVIDERS_PRIORITY_ARROW}. Event pages render a weaker card when a musician-entity has no music link.`,
      ),
    );
  }
  return findings;
}

// ---------------------------------------------------------------------------
// Reward-hack-proof substantiveness audits.
//
// These rules close the "any non-empty string passes" reward-hack on
// `description`, `description_paragraphs`, `lineup_text`, `tags`, and the
// `is_music_event: false` declaration. Each compares the draft against
// fields it already declares (`title`, `venue_name`, `venue_city`,
// `event_type`, `performers`) so the rules stay structural — no hardcoded
// location/language/event taxonomy.
// ---------------------------------------------------------------------------

// Per-slot substance audit on the intro (`description.intro`, mapped
// to wire `description`). Findings cite the slot name so the agent
// touches the input field, not the wire path.
function auditDescriptionSubstance(data: EventDraftData): AuditFinding[] {
  const description = data.description?.trim();
  // Missing/empty is already flagged by `auditContent`. Skip here so a
  // single missing-description draft doesn't pile two findings at the
  // same field.
  if (!description) return [];

  const findings: AuditFinding[] = [];
  const chars = description.length;
  const words = wordCount(description);

  if (chars < MIN_DESCRIPTION_CHARS) {
    findings.push(
      finding(
        "description.intro_too_short_chars",
        "description",
        `\`description.intro\` is ${chars} character${chars === 1 ? "" : "s"} (min ${MIN_DESCRIPTION_CHARS}).`,
        `\`description.intro\` is the feed-card hook and SEO snippet — it must be substantive. Aim for one full sentence (≥${MIN_DESCRIPTION_CHARS} chars, ≥${MIN_DESCRIPTION_WORDS} words).`,
      ),
    );
  }
  if (words < MIN_DESCRIPTION_WORDS) {
    findings.push(
      finding(
        "description.intro_too_few_words",
        "description",
        `\`description.intro\` has ${words} word${words === 1 ? "" : "s"} (min ${MIN_DESCRIPTION_WORDS}).`,
        `\`description.intro\` must be a full sentence, not a headline. Add concrete detail (programme, performer, room, lineage).`,
      ),
    );
  }

  const title = data.title?.trim() ?? "";
  if (title) {
    const { ratio } = tokenOverlap(description, title);
    if (ratio >= 0.8 && words < 15) {
      findings.push(
        finding(
          "description.intro_echoes_title",
          "description",
          `\`description.intro\` echoes the title ("${title}") at ${(ratio * 100).toFixed(0)}% overlap with only ${words} words.`,
          "The hook must add information beyond the title. Describe what happens, not the title again.",
        ),
      );
    }
  }

  const performers = (data.performers ?? []).map((p) => p.trim()).filter(Boolean);
  if (performers.length === 1) {
    const onlyPerformer = performers[0]!.toLowerCase();
    if (description.toLowerCase() === onlyPerformer) {
      findings.push(
        finding(
          "description.intro_only_performer_name",
          "description",
          `\`description.intro\` is just the performer name ("${performers[0]}").`,
          "A name is not a description. Replace with a sentence about the event itself (set, programme, room, lineage).",
        ),
      );
    }
  }

  return findings;
}

function isBannedLineupPlaceholder(value: string): boolean {
  const normalized = value.trim().toLowerCase();
  if (!normalized) return false;
  return (BANNED_LINEUP_PLACEHOLDERS as readonly string[]).includes(normalized);
}

function auditLineupPlaceholders(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];
  const lineup = data.lineup_text?.trim();
  if (lineup) {
    if (isBannedLineupPlaceholder(lineup)) {
      findings.push(
        finding(
          "lineup.banned_placeholder",
          "lineup_text",
          `\`lineup_text\` is a placeholder ("${lineup}").`,
          `Banned placeholders (${BANNED_LINEUP_PLACEHOLDERS.join(", ")}) are not a programme. Either fill the running order or omit the field entirely until you have one.`,
        ),
      );
    } else if (data.title?.trim() && tokenOverlap(lineup, data.title).ratio >= 0.9) {
      findings.push(
        finding(
          "lineup.echoes_title",
          "lineup_text",
          `\`lineup_text\` echoes the title ("${data.title}").`,
          "The lineup is the running order, not the title repeated. Replace with set times / support acts / programme line, or drop the field.",
        ),
      );
    }
  }
  // Apply placeholder check to `description` and paragraphs too — a one-word
  // "TBA" paragraph is just as much a reward-hack as `lineup_text: "TBA"`.
  const description = data.description?.trim();
  if (description && isBannedLineupPlaceholder(description)) {
    findings.push(
      finding(
        "description.banned_placeholder",
        "description",
        `\`description\` is a placeholder ("${description}").`,
        "Replace with a real one-sentence hook.",
      ),
    );
  }
  const paragraphs = data.description_paragraphs ?? [];
  for (const [index, paragraph] of paragraphs.entries()) {
    const trimmed = paragraph.trim();
    if (trimmed && isBannedLineupPlaceholder(trimmed)) {
      findings.push(
        finding(
          "paragraphs.banned_placeholder",
          `description_paragraphs[${index}]`,
          `Paragraph is a placeholder ("${trimmed}").`,
          "Replace with real body copy or remove this paragraph.",
        ),
      );
    }
  }
  return findings;
}

function escapeRegex(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function buildTemplateEchoPatterns(
  data: EventDraftData,
): Array<{ readonly label: string; readonly pattern: RegExp }> {
  const patterns: Array<{ label: string; pattern: RegExp }> = [];
  const venue = data.venue_name?.trim();
  const title = data.title?.trim();
  const headliner = (data.performers ?? [])
    .map((p) => p.trim())
    .filter(Boolean)[0];

  if (venue) {
    const v = escapeRegex(venue);
    patterns.push({
      label: `Event at ${venue}`,
      pattern: new RegExp(`^event at ${v}(?:\\s*\\([^)]+\\))?\\.?$`, "i"),
    });
    patterns.push({
      label: `${venue} presents`,
      pattern: new RegExp(`^${v} presents\\.?$`, "i"),
    });
  }
  if (headliner) {
    const h = escapeRegex(headliner);
    patterns.push({
      label: `${headliner} live`,
      pattern: new RegExp(`^${h} live\\.?$`, "i"),
    });
    patterns.push({
      label: `${headliner}.`,
      pattern: new RegExp(`^${h}\\.?$`, "i"),
    });
  }
  if (title && venue) {
    const t = escapeRegex(title);
    const v = escapeRegex(venue);
    patterns.push({
      label: `${title} at ${venue}`,
      pattern: new RegExp(`^${t} at ${v}\\.?$`, "i"),
    });
  }
  return patterns;
}

function auditLineupTemplateEcho(data: EventDraftData): AuditFinding[] {
  const patterns = buildTemplateEchoPatterns(data);
  if (patterns.length === 0) return [];

  const findings: AuditFinding[] = [];
  const targets: Array<{ field: string; value: string | null | undefined }> = [
    { field: "lineup_text", value: data.lineup_text },
    { field: "description", value: data.description },
  ];
  for (const [index, paragraph] of (data.description_paragraphs ?? []).entries()) {
    targets.push({ field: `description_paragraphs[${index}]`, value: paragraph });
  }
  for (const target of targets) {
    const trimmed = target.value?.trim();
    if (!trimmed) continue;
    for (const { label, pattern } of patterns) {
      if (pattern.test(trimmed)) {
        findings.push(
          finding(
            "voice.template_echo",
            target.field,
            `\`${target.field}\` matches the template "${label}".`,
            "Template-shaped copy ('Event at <venue>', '<performer>.', '<title> at <venue>') is reward-hack output, not editorial copy. Rewrite with concrete detail (programme, room, lineage, experience).",
          ),
        );
        break; // one finding per field, even if multiple templates match
      }
    }
  }
  return findings;
}

function auditTagSubstance(data: EventDraftData): AuditFinding[] {
  const tags = (data.tags ?? []).map((t) => t.trim()).filter(Boolean);
  // Empty `tags` is already flagged by `auditDiscoverability`; skip here.
  if (tags.length === 0) return [];

  const findings: AuditFinding[] = [];
  if (tags.length < MIN_TAGS_COUNT) {
    findings.push(
      finding(
        "tags.too_few",
        "tags",
        `Only ${tags.length} tag${tags.length === 1 ? "" : "s"} (min ${MIN_TAGS_COUNT}).`,
        `Add at least ${MIN_TAGS_COUNT} tags so the event surfaces in discovery. Avoid duplicates of \`venue_city\` and \`event_type\` — those route automatically.`,
      ),
    );
  }

  const lowered = tags.map((t) => t.toLowerCase());
  const city = data.venue_city?.trim().toLowerCase();
  const type = data.event_type?.trim().toLowerCase();
  const cityOrType = new Set([city, type].filter(Boolean) as string[]);

  if (cityOrType.size > 0) {
    const echoOnly = lowered.every((tag) => cityOrType.has(tag));
    if (echoOnly) {
      findings.push(
        finding(
          "tags.echo_only_routing",
          "tags",
          `Every tag is either \`venue_city\` ("${data.venue_city ?? ""}") or \`event_type\` ("${data.event_type ?? ""}").`,
          "`tags` are for genre / mood / scene / community signals beyond the city and event type the platform already routes on. Add at least one tag that names something specific about this event.",
        ),
      );
    }
  }

  // Lowercase + no leading `#`. The platform routes on the literal
  // value, so `Techno` ≠ `techno` and `#live` is its own bucket; both
  // split discovery. Don't auto-normalize — surface the bug so the
  // agent learns the rule.
  for (const [index, tagRaw] of tags.entries()) {
    const isUppercase = tagRaw !== tagRaw.toLowerCase();
    const startsWithHash = tagRaw.startsWith("#");
    if (isUppercase || startsWithHash) {
      findings.push(
        finding(
          "tags.shape",
          `tags[${index}]`,
          `Tag "${tagRaw}" must be lowercase and have no leading \`#\`.`,
          "Lowercase the tag and drop any leading `#`. The platform routes on the literal value.",
        ),
      );
    }
  }

  return findings;
}

/**
 * Every named performer must have a matching `entities[]` row by name
 * — exact equality after a content-agnostic normalize pass
 * (case-fold, NFD accent-fold, `&`/`+` → `and`, whitespace collapse).
 * Coverage by count alone is reward-hackable — one entity with any
 * name passes a count check; a name-matched row per performer is what
 * the page renderer actually needs. `links: null` on the entity is
 * acceptable when no canonical URL exists; the rule is about presence
 * + name parity, not link coverage. Mis-attribution detection is out
 * of scope.
 */
function auditParticipantEntityCoverage(data: EventDraftData): AuditFinding[] {
  const performers = (data.performers ?? []).map((p) => p.trim()).filter(Boolean);
  if (performers.length === 0) return [];
  const entityNames = (data.entities ?? []).map((e) => e.name);
  const missing = findMissingEntityCoverage(performers, entityNames);
  if (missing.length === 0) return [];
  const quoted = missing.map((name) => `"${name}"`).join(", ");
  return [
    finding(
      "entities.missing_performer_parity",
      "entities",
      `Performers without a matching entity (name parity): ${quoted}.`,
      `\`performers\` is a roster; \`entities\` is the discoverable People & Places surface. Add one entity per performer with \`name\` mirroring the performer string (case, accents, and \`&\`/\`+\` ↔ \`and\` are normalised; everything else must match). \`links: null\` is acceptable when no canonical URL exists; do not invent one. For musicians, prioritise ${MUSIC_PROVIDERS_PRIORITY_ARROW} when available.`,
      { missing_entities: missing },
    ),
  ];
}

function urlContainsMusicProvider(url: string): boolean {
  const provider = detectEmbedProvider(url);
  return provider != null && MUSIC_PROVIDER_IDS.has(provider.id);
}

function findMusicProviderInProse(prose: string): string | null {
  // Cheap URL extractor — every match is fed back through `detectEmbedProvider`
  // so we never invent a music classification, only confirm one.
  const matches = prose.match(/https?:\/\/\S+/gi) ?? [];
  for (const candidate of matches) {
    const cleaned = candidate.replace(/[.,);\]]+$/u, "");
    if (urlContainsMusicProvider(cleaned)) return cleaned;
  }
  return null;
}

function auditMusicEvidenceConsistency(data: EventDraftData): AuditFinding[] {
  // Only fires when the draft DECLARES non-music. The contradictory case
  // `is_music_event: true` without music signals is covered by
  // `ruleMusicWithoutAnySignal`. Top-level `embed_urls[]` contradiction is
  // covered by `ruleMusicNonMusicWithEmbeds`. This rule extends the same
  // invariant to entity links and prose URLs so the boolean alone can't
  // waive structural music evidence.
  if (data.is_music_event !== false) return [];

  const findings: AuditFinding[] = [];
  for (const [entityIdx, entity] of (data.entities ?? []).entries()) {
    for (const [linkIdx, link] of (entity.links ?? []).entries()) {
      if (urlContainsMusicProvider(link.url)) {
        findings.push(
          finding(
            "integrity.entity_music_link_with_non_music",
            `entities[${entityIdx}].links[${linkIdx}].url`,
            `\`is_music_event: false\` but \`entities[${entityIdx}].links[${linkIdx}]\` is a music-platform URL (${link.url}).`,
            "Either (a) set `is_music_event: true` and satisfy the music-specific audits — including adding exactly one event-level music embed, otherwise the next lint pass blocks on `embeds.missing_for_music_event` — or (b) remove the music-platform link from this entity. Music evidence and the music-event flag must agree.",
          ),
        );
      }
    }
  }

  const proseTargets: Array<{ field: string; value: string | null | undefined }> = [
    { field: "description", value: data.description },
    { field: "lineup_text", value: data.lineup_text },
  ];
  for (const [index, paragraph] of (data.description_paragraphs ?? []).entries()) {
    proseTargets.push({
      field: `description_paragraphs[${index}]`,
      value: paragraph,
    });
  }
  for (const { field, value } of proseTargets) {
    if (!value) continue;
    const hit = findMusicProviderInProse(value);
    if (hit) {
      findings.push(
        finding(
          "integrity.prose_music_link_with_non_music",
          field,
          `\`is_music_event: false\` but \`${field}\` contains a music-platform URL (${hit}).`,
          "Either set `is_music_event: true` and satisfy the music-specific audits, or remove the music-platform URL from prose. Music evidence and the music-event flag must agree.",
        ),
      );
    }
  }

  return findings;
}

// ---------------------------------------------------------------------------
// Cross-field contradictions
//
// Each rule is a pure structural predicate on `EventDraftData` — boolean
// ands, string equality (case-folded), array intersection, numeric
// comparisons. None pattern-match free-form classification fields
// (`event_type`, `entity_type`, `event_role`, tag values); see AGENTS.md.
// ---------------------------------------------------------------------------

const LINEUP_LOGISTICS_REGEX = /\b(doors|start|end)\b/i;
const RECURRING_SERIES_MIN_RANGES = 3;
const RECURRING_SERIES_MAX_GAP_MS = 7 * 24 * 60 * 60 * 1000;

function lower(value: string | null | undefined): string {
  return value == null ? "" : value.trim().toLowerCase();
}

function ruleStatusPostponedSoldOut(data: EventDraftData): AuditFinding[] {
  if (!(data.is_postponed && data.is_sold_out)) return [];
  return [
    finding(
      "integrity.postponed_and_sold_out",
      "is_sold_out",
      "An event marked postponed cannot also be sold out for the new date — the new-date capacity has not been on sale.",
      "Drop `is_sold_out` unless the new-date capacity is genuinely sold out.",
    ),
  ];
}

function ruleTemporalRangeOverlap(data: EventDraftData): AuditFinding[] {
  const ranges = data.event_datetime_ranges;
  if (ranges.length < 2) return [];
  const intervals = ranges.map((r) => {
    const start = parseAmsterdamDateTime(r.start);
    const stop = r.stop != null ? parseAmsterdamDateTime(r.stop) : start;
    return { start, stop };
  });
  const findings: AuditFinding[] = [];
  for (let i = 0; i < intervals.length; i += 1) {
    for (let j = i + 1; j < intervals.length; j += 1) {
      const a = intervals[i]!;
      const b = intervals[j]!;
      if (a.start == null || a.stop == null || b.start == null || b.stop == null) continue;
      if (a.start < b.stop && b.start < a.stop) {
        findings.push(
          finding(
            "integrity.range_overlap",
            "event_datetime_ranges",
            `Datetime ranges [${i}] and [${j}] overlap — recurring events should use disjoint ranges.`,
            "Split the overlapping ranges, or drop the redundant one. A multi-day festival should use one range per distinct day.",
          ),
        );
      }
    }
  }
  return findings;
}

// Soft hint; easy to lift if it produces false positives on legitimate
// short series (festivals with daily slots on the same weekday).
function ruleTemporalRecurringSeries(data: EventDraftData): AuditFinding[] {
  const ranges = data.event_datetime_ranges;
  if (ranges.length < RECURRING_SERIES_MIN_RANGES) return [];
  const starts = ranges
    .map((r) => parseAmsterdamDateTime(r.start))
    .filter((t): t is number => t != null)
    .sort((a, b) => a - b);
  if (starts.length < RECURRING_SERIES_MIN_RANGES) return [];
  const weekday = new Date(starts[0]!).getDay();
  for (let i = 1; i < starts.length; i += 1) {
    if (new Date(starts[i]!).getDay() !== weekday) return [];
    if (starts[i]! - starts[i - 1]! > RECURRING_SERIES_MAX_GAP_MS) return [];
  }
  return [
    finding(
      "integrity.recurring_series_in_one_draft",
      "event_datetime_ranges",
      `Event has ${ranges.length} datetime ranges that look like a recurring weekly series (same weekday, < 7 days apart).`,
      "Split into one draft per occurrence so users can discover, save, and share a specific date.",
    ),
  ];
}

function rulePricingFreeWithTicketingUrl(data: EventDraftData): AuditFinding[] {
  if (data.pricing == null) return [];
  if (!data.pricing.free) return [];
  const url = data.ticketing_url?.trim();
  if (!url) return [];
  return [
    finding(
      "integrity.free_with_ticketing_url",
      "ticketing_url",
      "Event is marked `pricing.free: true` but carries a `ticketing_url`. Free events don't need a ticket URL.",
      "Drop `ticketing_url`, or set `pricing: { free: false, amount: 0, currency: ... }` for registration-gated events.",
    ),
  ];
}

function ruleMusicNonMusicWithEmbeds(data: EventDraftData): AuditFinding[] {
  if (data.is_music_event) return [];
  const count = data.embed_urls.length;
  if (count === 0) return [];
  return [
    finding(
      "integrity.non_music_with_embeds",
      "embed_urls",
      `\`is_music_event: false\` but \`embed_urls\` has ${count} entr${count === 1 ? "y" : "ies"}. Embeds are music-specific.`,
      "Either remove `embed_urls` or set `is_music_event: true`.",
    ),
  ];
}

function ruleMusicWithoutAnySignal(data: EventDraftData): AuditFinding[] {
  if (!data.is_music_event) return [];
  if (data.performers.length > 0) return [];
  if (data.entities.length > 0) return [];
  if (data.embed_urls.length > 0) return [];
  return [
    finding(
      "integrity.music_without_signal",
      "performers",
      "Music event has no performers, no entities, and no embeds — nothing on the page identifies who's playing.",
      "Add at least one of: a `performers[]` name, an `entities[]` row with a canonical music link, or an `embed_urls[]` entry for the headliner.",
    ),
  ];
}

function ruleEntityPerformerDisjoint(data: EventDraftData): AuditFinding[] {
  if (data.entities.length === 0 || data.performers.length === 0) return [];
  // Share the same name-parity predicate as
  // `auditParticipantEntityCoverage` so the two rules can't disagree:
  // a draft passes parity exactly when at least one performer has an
  // entity with the matching name (after case + accent normalize).
  const entityNames = data.entities.map((e) => e.name);
  const missing = findMissingEntityCoverage(data.performers, entityNames);
  if (missing.length < data.performers.length) return [];
  return [
    finding(
      "integrity.entity_performer_disjoint",
      "entities",
      `\`entities[]\` (${data.entities.length}) and \`performers[]\` (${data.performers.length}) share zero names.`,
      "Usually entities are the structured, link-carrying version of performers. If an entity is meant to be a promoter/organizer/venue/absent reference, mark its `entity_type` and `event_role` accordingly; otherwise mirror a performer string into `entities[].name` exactly (only case, accents, and `&`/`+` ↔ `and` are normalised).",
    ),
  ];
}

function ruleEntityDuplicateByTypeName(data: EventDraftData): AuditFinding[] {
  if (data.entities.length < 2) return [];
  const seen = new Map<string, number>();
  const findings: AuditFinding[] = [];
  data.entities.forEach((entity, index) => {
    const key = `${lower(entity.name)}|${lower(entity.entity_type)}`;
    if (!key || key === "|") return;
    const prior = seen.get(key);
    if (prior !== undefined) {
      findings.push(
        finding(
          "integrity.entity_duplicate_by_type_name",
          `entities[${index}]`,
          `entities[${prior}] and entities[${index}] are duplicates by (name, entity_type) = ("${entity.name}", "${entity.entity_type}").`,
          "Merge into one entity, combining `description`, `event_role`, and `links[]`.",
        ),
      );
    } else {
      seen.set(key, index);
    }
  });
  return findings;
}

// Catches callers that skip `normalizeEventDraftData` (e.g., a future
// PATCH path that doesn't run the normalizer).
function ruleEntityDuplicatePerformers(data: EventDraftData): AuditFinding[] {
  if (data.performers.length < 2) return [];
  const seen = new Map<string, number>();
  const findings: AuditFinding[] = [];
  data.performers.forEach((name, index) => {
    const key = lower(name);
    if (!key) return;
    const prior = seen.get(key);
    if (prior !== undefined) {
      findings.push(
        finding(
          "integrity.duplicate_performers",
          "performers",
          `performers[${prior}] and performers[${index}] are duplicates ("${name}").`,
          "Deduplicate `performers[]`. The CLI normalizer does this automatically on `drafts create` and `publish`.",
        ),
      );
    } else {
      seen.set(key, index);
    }
  });
  return findings;
}

function ruleEntityNameEqualsVenue(data: EventDraftData): AuditFinding[] {
  const venue = lower(data.venue_name);
  if (!venue) return [];
  const findings: AuditFinding[] = [];
  data.entities.forEach((entity, index) => {
    if (lower(entity.name) === venue) {
      findings.push(
        finding(
          "integrity.entity_name_equals_venue",
          `entities[${index}].name`,
          `entities[${index}].name equals \`venue_name\` ("${data.venue_name}") — the venue is not a performer entity.`,
          "If the venue is also the presenter, use a distinct `entity_type` (e.g., `promoter`) and describe the role in `event_role`; otherwise drop the entity.",
        ),
      );
    }
  });
  return findings;
}

function ruleTitleEqualsVenue(data: EventDraftData): AuditFinding[] {
  const title = lower(data.title);
  const venue = lower(data.venue_name);
  if (!title || !venue || title !== venue) return [];
  return [
    finding(
      "integrity.title_equals_venue",
      "title",
      `\`title\` equals \`venue_name\` ("${data.venue_name}") — the event title should describe the event, not the venue.`,
      "Set `title` to the event's actual name (headliner, show title, programme, night series). `venue_name` is the separate top-level field.",
    ),
  ];
}

function ruleTitlePrefixesVenue(data: EventDraftData): AuditFinding[] {
  const title = lower(data.title);
  const venue = lower(data.venue_name);
  if (!title || !venue) return [];
  const prefixes = [`${venue} — `, `${venue} - `, `${venue}: `, `${venue} @ `];
  if (!prefixes.some((p) => title.startsWith(p))) return [];
  return [
    finding(
      "integrity.title_prefixes_venue",
      "title",
      `\`title\` prefixes the venue name ("${data.venue_name}"). The venue already renders in the \`venue_name\` field.`,
      "Drop the venue prefix from `title`. Feed cards and the event page render venue separately.",
    ),
  ];
}

function ruleDescriptionContainsVenue(data: EventDraftData): AuditFinding[] {
  const description = data.description?.trim();
  if (!description) return [];
  const venue = data.venue_name.trim();
  if (!venue) return [];
  if (!description.toLowerCase().includes(venue.toLowerCase())) return [];
  return [
    finding(
      "integrity.description_contains_venue",
      "description",
      `\`description\` contains \`venue_name\` ("${venue}") verbatim.`,
      "The venue renders separately on the event page. Replace the venue mention with what's actually happening (programme, lineup, room, experience).",
    ),
  ];
}

function ruleDescriptionEqualsFirstParagraph(data: EventDraftData): AuditFinding[] {
  const description = data.description?.trim();
  if (!description) return [];
  const first = data.description_paragraphs[0]?.trim();
  if (!first) return [];
  if (description !== first) return [];
  return [
    finding(
      "integrity.description_equals_first_paragraph",
      "description",
      "`description` is byte-identical to `description_paragraphs[0]` — the hook and first paragraph duplicate.",
      "Make them distinct: the hook is a compact sentence; paragraph one adds a new angle (programme, room, lineage, experience).",
    ),
  ];
}

function ruleLineupEqualsTitle(data: EventDraftData): AuditFinding[] {
  const lineup = lower(data.lineup_text);
  const title = lower(data.title);
  if (!lineup || !title || lineup !== title) return [];
  return [
    finding(
      "integrity.lineup_equals_title",
      "lineup_text",
      "`lineup_text` equals `title` — the lineup should describe the running order, not repeat the title.",
      "Replace with set times, support acts, or the programme line. Drop the field if there's no programme.",
    ),
  ];
}

function ruleLineupHasLogistics(data: EventDraftData): AuditFinding[] {
  const lineup = data.lineup_text?.trim();
  if (!lineup) return [];
  const hasLogisticsToken = LINEUP_LOGISTICS_REGEX.test(lineup);
  const hasIsoTimestamp = DATETIME_AMSTERDAM_REGEX_UNANCHORED.test(lineup);
  if (!hasLogisticsToken && !hasIsoTimestamp) return [];
  const what = hasIsoTimestamp ? "an ISO timestamp" : "logistics tokens (`doors`/`start`/`end`)";
  return [
    finding(
      "integrity.lineup_has_logistics",
      "lineup_text",
      `\`lineup_text\` contains ${what}.`,
      "Logistics belong in `event_datetime_ranges` and the pricing/tickets fields. `lineup_text` is programme content — set times, running order, support acts.",
    ),
  ];
}

function auditContradictions(data: EventDraftData): AuditFinding[] {
  return [
    ...ruleStatusPostponedSoldOut(data),
    ...ruleTemporalRangeOverlap(data),
    ...ruleTemporalRecurringSeries(data),
    ...rulePricingFreeWithTicketingUrl(data),
    ...ruleMusicNonMusicWithEmbeds(data),
    ...ruleMusicWithoutAnySignal(data),
    ...ruleEntityPerformerDisjoint(data),
    ...ruleEntityDuplicateByTypeName(data),
    ...ruleEntityDuplicatePerformers(data),
    ...ruleEntityNameEqualsVenue(data),
    ...ruleTitleEqualsVenue(data),
    ...ruleTitlePrefixesVenue(data),
    ...ruleDescriptionContainsVenue(data),
    ...ruleDescriptionEqualsFirstParagraph(data),
    ...ruleLineupEqualsTitle(data),
    ...ruleLineupHasLogistics(data),
  ];
}

// ---------------------------------------------------------------------------
// Formatter
// ---------------------------------------------------------------------------

// Display-only filter for token-overlap findings. The shared `tokenize()`
// drops length-≤2 tokens but keeps every word past that, so common English
// stop-words leak into the intersection set and bury the actually-shared
// content tokens. Filter at the formatter — keeps `ratio` arithmetic stable
// and the JSON `data.overlap_tokens` complete for machine consumers.
const OVERLAP_DISPLAY_STOPWORDS = new Set([
  "the", "and", "for", "with", "are", "from", "this", "that", "than",
  "into", "out", "but", "not", "you", "your", "all", "any", "one",
  "our", "their", "they", "have", "has", "had", "was", "were", "will",
]);
const OVERLAP_DISPLAY_LIMIT = 10;

function formatOverlapLine(data: AuditFinding["data"]): string | null {
  const raw = data?.overlap_tokens;
  if (!Array.isArray(raw) || raw.length === 0) return null;
  const filtered = raw
    .filter(
      (t): t is string =>
        typeof t === "string" && !OVERLAP_DISPLAY_STOPWORDS.has(t),
    )
    .sort();
  if (filtered.length === 0) return null;
  const shown = filtered.slice(0, OVERLAP_DISPLAY_LIMIT);
  const tail =
    filtered.length > OVERLAP_DISPLAY_LIMIT
      ? ` (+${filtered.length - OVERLAP_DISPLAY_LIMIT} more)`
      : "";
  const ratio =
    typeof data?.overlap_ratio === "number"
      ? ` (${(data.overlap_ratio * 100).toFixed(0)}%)`
      : "";
  return `    overlap${ratio}: ${shown.join(", ")}${tail}`;
}

export function formatAuditFindings(findings: AuditFinding[]): string {
  const count = findings.length;
  const lines: string[] = [
    `\nAudit: ${count} issue${count === 1 ? "" : "s"} found:\n`,
  ];

  for (const f of findings) {
    lines.push(`  ${f.field}`);
    lines.push(`    ${f.message}`);
    lines.push(`    -> ${f.action}`);
    const overlapLine = formatOverlapLine(f.data);
    if (overlapLine) lines.push(overlapLine);
    lines.push(`    rule: ${f.inline_rule} (charter: ${f.charter_anchor})\n`);
  }

  return lines.join("\n");
}
