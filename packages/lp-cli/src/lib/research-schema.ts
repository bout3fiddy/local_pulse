import { Type, type Static } from "@sinclair/typebox";
import Ajv from "ajv";

const FeaturedPersonSchema = Type.Object({
  name: Type.String(),
  type: Type.Optional(Type.String()),
  genre: Type.Optional(Type.String()),
  socials: Type.Optional(Type.Array(Type.String())),
  context: Type.Optional(Type.String()),
});

const OrganizerSchema = Type.Object({
  name: Type.String(),
  socials: Type.Optional(Type.Array(Type.String())),
  context: Type.Optional(Type.String()),
});

const VenueSchema = Type.Object({
  name: Type.Optional(Type.String()),
  city: Type.Optional(Type.String()),
  google_place_id: Type.Optional(Type.String()),
  context: Type.Optional(Type.String()),
});

const EventSchema = Type.Object({
  title: Type.Optional(Type.String()),
  date: Type.Optional(Type.String()),
  type: Type.Optional(Type.String()),
  price: Type.Optional(Type.String()),
  urls: Type.Optional(Type.Array(Type.String())),
  ticket_url: Type.Optional(Type.String()),
  context: Type.Optional(Type.String()),
});

export const ResearchPayloadSchema = Type.Object({
  featured: Type.Optional(Type.Array(FeaturedPersonSchema)),
  organizer: Type.Optional(OrganizerSchema),
  venue: Type.Optional(VenueSchema),
  event: Type.Optional(EventSchema),
  context: Type.Optional(Type.String()),
});

export type ResearchPayload = Static<typeof ResearchPayloadSchema>;

const ajv = new Ajv({ allErrors: true });
const validate = ajv.compile(ResearchPayloadSchema);

export function validateResearchPayload(data: unknown): ResearchPayload {
  // Backward compat: accept legacy "performers" key as "featured"
  if (data && typeof data === "object" && "performers" in data && !("featured" in data)) {
    const { performers, ...rest } = data as Record<string, unknown>;
    data = { ...rest, featured: performers };
  }
  if (validate(data)) {
    return data;
  }
  const messages = (validate.errors ?? []).map((e) => `${e.instancePath || "/"}: ${e.message}`);
  throw new Error(`Invalid research payload:\n${messages.join("\n")}`);
}

export function generateResearchSkeleton(): ResearchPayload {
  return {
    featured: [
      {
        name: "DJ Nobu",
        type: "DJ",
        genre: "techno",
        socials: [
          "https://instagram.com/djnobu",
          "https://ra.co/dj/djnobu",
          "https://soundcloud.com/djnobu",
          "https://djnobu.bandcamp.com",
          "https://open.spotify.com/artist/0abc123",
        ],
        context:
          "Berlin-based Japanese DJ, known for long hypnotic sets. Resident at Future Terror (Tokyo). Recent release: 'Prism' on Bitta (2025).",
      },
      {
        name: "Nene H",
        type: "DJ",
        genre: "experimental electronic",
        socials: [
          "https://instagram.com/nenehmusic",
          "https://ra.co/dj/neneh",
        ],
        context: "Support. Tehran-born, Berlin-based. Known for deconstructed club music.",
      },
    ],
    organizer: {
      name: "Dekmantel",
      socials: [
        "https://instagram.com/daboratorium",
        "https://www.dekmantel.com",
        "https://ra.co/promoters/16478",
      ],
      context: "Amsterdam-based collective, running events since 2007. Annual festival + club nights.",
    },
    venue: {
      name: "Shelter",
      city: "Amsterdam",
      google_place_id: "ChIJX8_place_id_example",
      context: "Underground club beneath A'DAM Tower, 350 capacity, one room, Funktion-One sound.",
    },
    event: {
      title: "Shelter Presents: DJ Nobu",
      date: "2026-03-14T22:00:00+01:00",
      type: "club night",
      price: "€15-25",
      urls: [
        "https://ra.co/events/1234567",
        "https://www.dekmantel.com/events/shelter-nobu",
      ],
      ticket_url: "https://tickets.example.com/shelter-nobu",
      context:
        "Part of ADE week. Doors at 22:00. Cash only at door. DJ Nobu plays an extended 4-hour set.",
    },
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

  if (payload.featured?.length) {
    const lines = payload.featured.map((p) => {
      const parts = [`- ${p.name}`];
      const attrs: string[] = [];
      if (p.type) attrs.push(p.type);
      if (p.genre) attrs.push(p.genre);
      if (attrs.length) parts[0] += ` (${attrs.join(", ")})`;
      if (p.socials?.length) parts.push(`  Profiles: ${p.socials.join(", ")}`);
      if (p.context) parts.push(`  ${p.context}`);
      return parts.join("\n");
    });
    sections.push(`## Featured\n${lines.join("\n")}`);
  }

  if (payload.organizer?.name) {
    const lines = [`- ${payload.organizer.name}`];
    if (payload.organizer.socials?.length) {
      lines.push(`  Profiles: ${payload.organizer.socials.join(", ")}`);
    }
    if (payload.organizer.context) {
      lines.push(`  ${payload.organizer.context}`);
    }
    sections.push(`## Organizer\n${lines.join("\n")}`);
  }

  if (payload.venue?.context) {
    sections.push(`## Venue\n${payload.venue.context}`);
  }

  if (payload.event) {
    const eventParts: string[] = [];
    if (payload.event.type) eventParts.push(`Type: ${payload.event.type}`);
    if (payload.event.price) eventParts.push(`Price: ${payload.event.price}`);
    if (payload.event.context) eventParts.push(payload.event.context);
    if (eventParts.length) {
      sections.push(`## Event\n${eventParts.join("\n")}`);
    }
  }

  if (payload.context?.trim()) {
    sections.push(`## Additional context\n${payload.context.trim()}`);
  }

  return sections.join("\n\n");
}
