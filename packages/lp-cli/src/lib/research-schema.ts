import { Type, type Static } from "@sinclair/typebox";
import Ajv from "ajv";

const PerformerSchema = Type.Object({
  name: Type.String(),
  genre: Type.Optional(Type.String()),
  socials: Type.Optional(Type.Array(Type.String())),
});

const OrganizerSchema = Type.Object({
  name: Type.String(),
  socials: Type.Optional(Type.Array(Type.String())),
});

const VenueSchema = Type.Object({
  name: Type.Optional(Type.String()),
  city: Type.Optional(Type.String()),
  google_place_id: Type.Optional(Type.String()),
});

const EventSchema = Type.Object({
  title: Type.Optional(Type.String()),
  date: Type.Optional(Type.String()),
  price: Type.Optional(Type.String()),
  urls: Type.Optional(Type.Array(Type.String())),
  ticket_url: Type.Optional(Type.String()),
});

export const ResearchPayloadSchema = Type.Object({
  performers: Type.Optional(Type.Array(PerformerSchema)),
  organizer: Type.Optional(OrganizerSchema),
  venue: Type.Optional(VenueSchema),
  event: Type.Optional(EventSchema),
  context: Type.Optional(Type.String()),
});

export type ResearchPayload = Static<typeof ResearchPayloadSchema>;

const ajv = new Ajv({ allErrors: true });
const validate = ajv.compile(ResearchPayloadSchema);

export function validateResearchPayload(data: unknown): ResearchPayload {
  if (validate(data)) {
    return data;
  }
  const messages = (validate.errors ?? []).map((e) => `${e.instancePath || "/"}: ${e.message}`);
  throw new Error(`Invalid research payload:\n${messages.join("\n")}`);
}

export function generateResearchSkeleton(): ResearchPayload {
  return {
    performers: [
      { name: "", genre: "", socials: [] },
    ],
    organizer: { name: "", socials: [] },
    venue: { name: "", city: "", google_place_id: "" },
    event: { title: "", date: "", price: "", urls: [], ticket_url: "" },
    context: "",
  };
}

export function mapResearchToUploadFields(
  payload: ResearchPayload,
): {
  title?: string;
  datetime?: string;
  city?: string;
  venue?: string;
  venuePlaceId?: string;
  urls?: string[];
  ticketUrl?: string;
} {
  return {
    title: payload.event?.title || undefined,
    datetime: payload.event?.date || undefined,
    city: payload.venue?.city || undefined,
    venue: payload.venue?.name || undefined,
    venuePlaceId: payload.venue?.google_place_id || undefined,
    urls: payload.event?.urls?.length ? payload.event.urls : undefined,
    ticketUrl: payload.event?.ticket_url || undefined,
  };
}

export function stitchResearchContext(payload: ResearchPayload): string {
  const sections: string[] = [];

  if (payload.performers?.length) {
    const lines = payload.performers.map((p) => {
      const attrs: string[] = [];
      if (p.genre) attrs.push(`genre: ${p.genre}`);
      if (p.socials?.length) attrs.push(`socials: ${p.socials.join(", ")}`);
      const suffix = attrs.length ? ` [${attrs.join("] [")}]` : "";
      return `- ${p.name}${suffix}`;
    });
    sections.push(`## Performers\n${lines.join("\n")}`);
  }

  if (payload.organizer?.name) {
    const attrs: string[] = [];
    if (payload.organizer.socials?.length) {
      attrs.push(`socials: ${payload.organizer.socials.join(", ")}`);
    }
    const suffix = attrs.length ? ` [${attrs.join("] [")}]` : "";
    sections.push(`## Organizer\n- ${payload.organizer.name}${suffix}`);
  }

  if (payload.event?.price) {
    sections.push(`## Price\n${payload.event.price}`);
  }

  if (payload.context?.trim()) {
    sections.push(`## Context\n${payload.context.trim()}`);
  }

  return sections.join("\n\n");
}
