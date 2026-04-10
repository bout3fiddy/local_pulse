/**
 * Event draft quality audit — checks content sufficiency beyond schema
 * validation. Modeled after the deleted research-audit.ts, redesigned for
 * the EventDraftData shape.
 *
 * Schema validation (validateEventDraftData) checks types and required fields.
 * This audit checks whether the payload has enough meaningful data for a
 * useful, publishable event page.
 */

import type { EventDraftData, EventEntityDraft } from "./event-draft-data";

export type AuditFinding = {
  field: string;
  message: string;
  action: string;
};

export type AuditResult = {
  pass: boolean;
  findings: AuditFinding[];
};

const PLACEHOLDER_PATTERNS = /^(test|tbd|untitled|placeholder|todo|xxx|asdf|temp)$/i;

function finding(field: string, message: string, action: string): AuditFinding {
  return { field, message, action };
}

export function auditEventDraftData(data: EventDraftData): AuditResult {
  const findings = [
    ...auditCoreFields(data),
    ...auditDiscoverability(data),
    ...auditContent(data),
    ...auditPricing(data),
    ...auditLineup(data),
    ...auditEntities(data),
  ];
  return { pass: findings.length === 0, findings };
}

// ---------------------------------------------------------------------------
// Core fields — block-worthy if trivial
// ---------------------------------------------------------------------------

function auditCoreFields(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];

  if (data.title.trim().length <= 3 || PLACEHOLDER_PATTERNS.test(data.title.trim())) {
    findings.push(
      finding(
        "title",
        `Title "${data.title}" looks like a placeholder.`,
        "Set title to the actual event name.",
      ),
    );
  }

  if (data.venue_name.trim().length <= 2 || PLACEHOLDER_PATTERNS.test(data.venue_name.trim())) {
    findings.push(
      finding(
        "venue_name",
        `Venue name "${data.venue_name}" looks like a placeholder.`,
        "Set venue_name to the actual venue name.",
      ),
    );
  }

  const now = new Date();
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const hasCurrentOrFutureDate = data.event_datetime_ranges.some((range) => {
    const start = new Date(range.start);
    return start >= todayStart;
  });
  if (!hasCurrentOrFutureDate) {
    findings.push(
      finding(
        "event_datetime_ranges",
        "All datetime ranges are in the past.",
        "Set at least one event_datetime_ranges[].start to a current or future date.",
      ),
    );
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
        "venue_city",
        "No venue city provided.",
        "Set venue_city to the city where the venue is located. Events without a city cannot be routed or discovered.",
      ),
    );
  }

  if (!data.event_type?.trim()) {
    findings.push(
      finding(
        "event_type",
        "No event type provided.",
        "Set event_type (e.g., 'concert', 'club night', 'festival', 'exhibition', 'food event', 'market').",
      ),
    );
  }

  if (!data.tags?.length) {
    findings.push(
      finding(
        "tags",
        "No tags provided.",
        "Add at least one tag for discoverability (e.g., 'techno', 'jazz', 'food', 'art').",
      ),
    );
  }

  return findings;
}

// ---------------------------------------------------------------------------
// Content — description or description_paragraphs
// ---------------------------------------------------------------------------

function auditContent(data: EventDraftData): AuditFinding[] {
  const hasDescription = !!data.description?.trim();
  const hasParagraphs = !!data.description_paragraphs?.length && data.description_paragraphs.some((p) => p.trim().length > 0);

  if (!hasDescription && !hasParagraphs) {
    return [
      finding(
        "description",
        "No event description provided.",
        "Add a description (short summary) or description_paragraphs (detailed body text). At least one is needed for the event page.",
      ),
    ];
  }
  return [];
}

// ---------------------------------------------------------------------------
// Pricing — pricing object + ticketing_url
// ---------------------------------------------------------------------------

function auditPricing(data: EventDraftData): AuditFinding[] {
  const findings: AuditFinding[] = [];

  if (data.pricing == null) {
    findings.push(
      finding(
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
          "pricing",
          "Event is marked as free but has a non-zero price amount (amount will be ignored).",
          "Remove pricing.amount or set free: false.",
        ),
      );
    }
  } else {
    if (data.pricing.amount != null && data.pricing.amount === 0) {
      findings.push(
        finding(
          "pricing.amount",
          "Event is marked as paid but amount is 0.",
          "Set free: true, or set amount to the actual ticket price.",
        ),
      );
    }
    if (data.pricing.amount == null) {
      findings.push(
        finding(
          "pricing.amount",
          "Event is not free but has no price amount.",
          "Set pricing.amount to the ticket price (e.g., 25).",
        ),
      );
    }
    if (!data.pricing.currency) {
      findings.push(
        finding(
          "pricing.currency",
          "Event has a price but no currency.",
          "Set pricing.currency (e.g., 'EUR', 'USD', 'GBP').",
        ),
      );
    }
    if (!data.ticketing_url?.trim()) {
      findings.push(
        finding(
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
// Lineup — performers or entities
// ---------------------------------------------------------------------------

function auditLineup(data: EventDraftData): AuditFinding[] {
  const hasPerformers = !!data.performers?.length;
  const hasEntities = !!data.entities?.length;

  if (!hasPerformers && !hasEntities) {
    return [
      finding(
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
  if (!entity.description?.trim()) {
    findings.push(
      finding(
        `entities[${index}].description`,
        `${label} has no description.`,
        `Add a short bio or description for ${entity.name}. Entity descriptions make the event page richer.`,
      ),
    );
  }

  if (!entity.event_role?.trim()) {
    findings.push(
      finding(
        `entities[${index}].event_role`,
        `${label} has no event role.`,
        `Set event_role for ${entity.name} (e.g., 'headliner', 'performer', 'DJ', 'speaker', 'visual artist').`,
      ),
    );
  }

  if (!entity.social_media || Object.keys(entity.social_media).length === 0) {
    findings.push(
      finding(
        `entities[${index}].social_media`,
        `${label} has no social media links.`,
        `Add social_media for ${entity.name} (e.g., {"instagram": "handle", "spotify": "url"}). Social links help with discovery.`,
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Formatter
// ---------------------------------------------------------------------------

export function formatAuditFindings(findings: AuditFinding[]): string {
  const count = findings.length;
  const lines: string[] = [
    `\nAudit: ${count} issue${count === 1 ? "" : "s"} found:\n`,
  ];

  for (const f of findings) {
    lines.push(`  ${f.field}`);
    lines.push(`    ${f.message}`);
    lines.push(`    -> ${f.action}\n`);
  }

  return lines.join("\n");
}
