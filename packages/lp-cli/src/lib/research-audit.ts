import type { ResearchPayload } from "./research-schema";

export type AuditFinding = {
  field: string;
  message: string;
  action: string;
  severity: "error";
};

export type AuditResult = {
  pass: boolean;
  findings: AuditFinding[];
};

export function auditResearchPayload(payload: ResearchPayload): AuditResult {
  const findings: AuditFinding[] = [];

  auditFeatured(payload, findings);
  auditOrganizer(payload, findings);
  auditVenue(payload, findings);
  auditEvent(payload, findings);

  return {
    pass: findings.length === 0,
    findings,
  };
}

function auditFeatured(payload: ResearchPayload, findings: AuditFinding[]): void {
  if (!payload.featured?.length) {
    findings.push({
      field: "featured",
      message: "No featured people provided.",
      action:
        "Read the event page for anyone mentioned (performers, chefs, hosts, speakers). Add each to featured[].",
      severity: "error",
    });
    return;
  }

  for (let i = 0; i < payload.featured.length; i++) {
    const person = payload.featured[i];
    const label = `featured[${i}] ('${person.name}')`;

    if (!person.type?.trim()) {
      findings.push({
        field: `featured[${i}].type`,
        message: `${label} has no type.`,
        action: `Set featured[${i}].type to their role (e.g., 'DJ', 'chef', 'host', 'speaker', 'visual artist').`,
        severity: "error",
      });
    }

    if (!person.socials?.length) {
      findings.push({
        field: `featured[${i}].socials`,
        message: `${label} has no social profiles.`,
        action: `Search '${person.name} instagram' and '${person.name} website'. Add URLs to featured[${i}].socials[].`,
        severity: "error",
      });
    }

    if (!person.context?.trim()) {
      findings.push({
        field: `featured[${i}].context`,
        message: `${label} has no context.`,
        action: `Search '${person.name}' and write a 1-2 sentence bio for featured[${i}].context.`,
        severity: "error",
      });
    }
  }
}

function auditOrganizer(payload: ResearchPayload, findings: AuditFinding[]): void {
  if (!payload.organizer?.name?.trim()) {
    findings.push({
      field: "organizer",
      message: "No organizer provided.",
      action: "Identify who is organizing this event and set organizer.name.",
      severity: "error",
    });
    return;
  }

  const name = payload.organizer.name;
  if (!payload.organizer.socials?.length) {
    findings.push({
      field: "organizer.socials",
      message: `Organizer '${name}' has no social profiles.`,
      action: `Search '${name} instagram' and '${name} website'. Add URLs to organizer.socials[].`,
      severity: "error",
    });
  }
}

function auditVenue(payload: ResearchPayload, findings: AuditFinding[]): void {
  if (!payload.venue?.name?.trim()) {
    findings.push({
      field: "venue",
      message: "No venue name provided.",
      action: "Identify the venue from the event page and set venue.name.",
      severity: "error",
    });
    return;
  }

  const name = payload.venue.name;
  if (!payload.venue.city?.trim()) {
    findings.push({
      field: "venue.city",
      message: `No city provided for venue '${name}'.`,
      action: `Set venue.city to the city where '${name}' is located.`,
      severity: "error",
    });
  }

  if (!payload.venue.google_place_id?.trim()) {
    const city = payload.venue.city?.trim() ?? "the city";
    findings.push({
      field: "venue.google_place_id",
      message: `No google_place_id for venue '${name}'.`,
      action: `Search Google Maps for '${name} ${city}' and extract the place ID from the share URL.`,
      severity: "error",
    });
  }
}

function auditEvent(payload: ResearchPayload, findings: AuditFinding[]): void {
  if (!payload.event) {
    findings.push({
      field: "event",
      message: "No event details provided.",
      action: "Extract the event title, date, and type from the event page and populate the event section.",
      severity: "error",
    });
    return;
  }

  if (!payload.event.title?.trim()) {
    findings.push({
      field: "event.title",
      message: "No event title provided.",
      action: "Set event.title to the event name from the source page.",
      severity: "error",
    });
  }

  if (!payload.event.date?.trim()) {
    findings.push({
      field: "event.date",
      message: "No event date provided.",
      action: "Set event.date in ISO 8601 format (e.g., '2026-04-05T11:30:00+02:00').",
      severity: "error",
    });
  }

  if (!payload.event.type?.trim()) {
    findings.push({
      field: "event.type",
      message: "No event type provided.",
      action:
        "Set event.type (e.g., 'club night', 'concert', 'food event', 'festival', 'exhibition', 'market').",
      severity: "error",
    });
  }

  if (!payload.event.urls?.length) {
    findings.push({
      field: "event.urls",
      message: "No event URLs provided.",
      action:
        "Add the source page URL to event.urls[]. Search for the event on RA, Facebook, or the venue's website and add those too.",
      severity: "error",
    });
  } else if (payload.event.urls.length === 1) {
    findings.push({
      field: "event.urls",
      message: "Only 1 event URL provided.",
      action:
        "Search for this event on RA (ra.co), Facebook Events, or the venue's website and add additional URLs to event.urls[].",
      severity: "error",
    });
  }

  const isFree = payload.event.price?.trim().toLowerCase() === "free";
  if (!payload.event.ticket_url?.trim() && !isFree) {
    findings.push({
      field: "event.ticket_url",
      message: "No ticket URL provided.",
      action:
        "Find the ticketing page for this event and set event.ticket_url. If the event is free, set event.price to 'Free'.",
      severity: "error",
    });
  }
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
