import type { ResearchPayload } from "./research-schema";

export type AuditFinding = {
  field: string;
  message: string;
  action: string;
};

export type AuditResult = {
  pass: boolean;
  findings: AuditFinding[];
};

export function auditResearchPayload(payload: ResearchPayload): AuditResult {
  const findings = [
    ...auditFeatured(payload),
    ...auditOrganizer(payload),
    ...auditVenue(payload),
    ...auditEvent(payload),
  ];

  return { pass: findings.length === 0, findings };
}

function finding(field: string, message: string, action: string): AuditFinding {
  return { field, message, action };
}

function auditFeatured(payload: ResearchPayload): AuditFinding[] {
  if (!payload.featured?.length) {
    return [
      finding(
        "featured",
        "No featured people provided.",
        "Read the event page for anyone mentioned (performers, chefs, hosts, speakers). Add each to featured[].",
      ),
    ];
  }

  const findings: AuditFinding[] = [];
  for (let i = 0; i < payload.featured.length; i++) {
    const person = payload.featured[i];
    const label = `featured[${i}] ('${person.name}')`;

    if (!person.type?.trim()) {
      findings.push(
        finding(
          `featured[${i}].type`,
          `${label} has no type.`,
          `Set featured[${i}].type to their role (e.g., 'DJ', 'chef', 'host', 'speaker', 'visual artist').`,
        ),
      );
    }

    if (!person.socials?.length) {
      findings.push(
        finding(
          `featured[${i}].socials`,
          `${label} has no social profiles.`,
          `Check the venue/organizer's Instagram for posts about this event — look for @${person.name.toLowerCase().replace(/\s+/g, '')} in tags or caption. If not tagged, search '${person.name} instagram'. Add verified URLs to featured[${i}].socials[].`,
        ),
      );
    }

    if (!person.context?.trim()) {
      findings.push(
        finding(
          `featured[${i}].context`,
          `${label} has no context.`,
          `Visit ${person.name}'s Instagram profile — pull genre, bio, and notable work for featured[${i}].context. Include any Spotify/Bandcamp/website links from their bio.`,
        ),
      );
    }
  }
  return findings;
}

function auditOrganizer(payload: ResearchPayload): AuditFinding[] {
  if (!payload.organizer?.name?.trim()) {
    return [
      finding("organizer", "No organizer provided.", "Identify who is organizing this event and set organizer.name."),
    ];
  }

  const name = payload.organizer.name;
  if (!payload.organizer.socials?.length) {
    return [
      finding(
        "organizer.socials",
        `Organizer '${name}' has no social profiles.`,
        `Find '${name}' on Instagram (browse their profile directly). Pull socials from their bio. Add URLs to organizer.socials[].`,
      ),
    ];
  }
  return [];
}

function auditVenue(payload: ResearchPayload): AuditFinding[] {
  if (!payload.venue?.name?.trim()) {
    return [finding("venue", "No venue name provided.", "Identify the venue from the event page and set venue.name.")];
  }

  const findings: AuditFinding[] = [];
  const name = payload.venue.name;

  if (!payload.venue.city?.trim()) {
    findings.push(
      finding("venue.city", `No city provided for venue '${name}'.`, `Set venue.city to the city where '${name}' is located.`),
    );
  }

  if (!payload.venue.google_place_id?.trim()) {
    const city = payload.venue.city?.trim() ?? "the city";
    findings.push(
      finding(
        "venue.google_place_id",
        `No google_place_id for venue '${name}'.`,
        `Search Google Maps for '${name} ${city}' and extract the place ID from the share URL.`,
      ),
    );
  }
  return findings;
}

function auditEvent(payload: ResearchPayload): AuditFinding[] {
  if (!payload.event) {
    return [
      finding(
        "event",
        "No event details provided.",
        "Extract the event title, date, and type from the event page and populate the event section.",
      ),
    ];
  }

  const findings: AuditFinding[] = [];

  if (!payload.event.title?.trim()) {
    findings.push(finding("event.title", "No event title provided.", "Set event.title to the event name from the source page."));
  }

  if (!payload.event.date?.trim()) {
    findings.push(
      finding("event.date", "No event date provided.", "Set event.date in ISO 8601 format (e.g., '2026-04-05T11:30:00+02:00')."),
    );
  }

  if (!payload.event.type?.trim()) {
    findings.push(
      finding(
        "event.type",
        "No event type provided.",
        "Set event.type (e.g., 'club night', 'concert', 'food event', 'festival', 'exhibition', 'market').",
      ),
    );
  }

  if (!payload.event.urls?.length) {
    findings.push(
      finding(
        "event.urls",
        "No event URLs provided.",
        "Add the source page URL to event.urls[]. Search for the event on RA, Facebook, or the venue's website and add those too.",
      ),
    );
  } else if (payload.event.urls.length === 1) {
    findings.push(
      finding(
        "event.urls",
        "Only 1 event URL provided.",
        "Search for this event on RA (ra.co), Facebook Events, or the venue's website and add additional URLs to event.urls[].",
      ),
    );
  }

  const isFree = payload.event.price?.trim().toLowerCase() === "free";
  if (!payload.event.ticket_url?.trim() && !isFree) {
    findings.push(
      finding(
        "event.ticket_url",
        "No ticket URL provided.",
        "Find the ticketing page for this event and set event.ticket_url. If the event is free, set event.price to 'Free'.",
      ),
    );
  }

  return findings;
}

export function formatAuditFindings(findings: AuditFinding[]): string {
  const count = findings.length;
  const lines: string[] = [
    `\nResearch payload audit failed. ${count} issue${count === 1 ? "" : "s"} found:\n`,
  ];

  for (const f of findings) {
    lines.push(`  ${f.field}`);
    lines.push(`    ${f.message}`);
    lines.push(`    -> ${f.action}\n`);
  }

  lines.push("Fix these issues and retry.\n");
  return lines.join("\n");
}
